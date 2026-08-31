#!/usr/bin/env python3
"""Safe Todo清单 CLI for macOS 3.14.x.

SQLite is always read-only. Mutations use the app's current authenticated HTTPS
sync protocol and verify cloud + local state. Secrets are never printed.
"""

import argparse
import datetime as dt
import fcntl
import json
import os
import plistlib
import re
import secrets
import sqlite3
import string
import struct
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

APP_NAME = "Todo清单"
BASE_URL = "https://www.evestudio.cn"
DB = Path.home() / "Library/Application Support/todo-list/todos.db"
BACKUP_STATE = Path.home() / "Library/Application Support/todo-list/critical-state-backup.json"
APP_INFO = Path("/Applications/Todo清单.app/Contents/Info.plist")
DEFAULT_STATE_DIR = Path.home() / "Library/Application Support/TodoListAgentSkill"
STATE_DIR = Path(os.environ.get("TODO_LIST_SKILL_STATE_DIR", str(DEFAULT_STATE_DIR))).expanduser()
SNAPSHOT_DIR = STATE_DIR / "snapshots"
LOCK_PATH = STATE_DIR / "mutation.lock"
COLS = ["task_id","user_id","task_content","task_describe","complete","deleted","create_time","update_time","sync_time","todo_time","day_start","reminder_time","task_sort","snow_add","snow_assess","standby_str1","standby_str2","standby_str3","standby_str4","standby_int1","status","version"]
KEYMAP = {"task_id":"taskId","user_id":"userId","task_content":"taskContent","task_describe":"taskDescribe","complete":"complete","deleted":"delete","create_time":"createTime","update_time":"updateTime","sync_time":"syncTime","todo_time":"todoTime","day_start":"dayStart","reminder_time":"reminderTime","task_sort":"taskSort","snow_add":"snowAdd","snow_assess":"snowAssess","standby_str1":"standbyStr1","standby_str2":"standbyStr2","standby_str3":"standbyStr3","standby_str4":"standbyStr4","standby_int1":"standbyInt1","status":"status","version":"version"}
LOCAL_EXPECTED_TO_API = {"task_content":"taskContent","task_describe":"taskDescribe","complete":"complete","deleted":"delete","todo_time":"todoTime","day_start":"dayStart","reminder_time":"reminderTime","task_sort":"taskSort","standby_int1":"standbyInt1"}

def emit(data, code=0): print(json.dumps(data,ensure_ascii=False,indent=2)); raise SystemExit(code)
def decode_state_entry(value):
    if isinstance(value,str): return json.loads(value)
    return value
def load_backup():
    raw=json.loads(BACKUP_STATE.read_text(encoding="utf-8")); backup=raw.get("backup")
    if not isinstance(backup,dict): raise RuntimeError("Todo清单 backup state is unavailable")
    return backup
def load_auth():
    user=decode_state_entry(load_backup().get("user"))
    if not isinstance(user,dict) or not user.get("userId") or not user.get("token"):
        raise RuntimeError("Todo清单 is not signed in or its auth state changed")
    return {"userId":user["userId"],"token":user["token"]}
def load_categories():
    state=decode_state_entry(load_backup().get("categoryState")) or {}
    result={"未分类":0}
    for item in state.get("list") or []:
        if not isinstance(item,dict) or item.get("delete"): continue
        name=str(item.get("categoryName") or "").strip()
        if name and item.get("categoryId") is not None: result[name]=int(item["categoryId"])
    return result
def app_version_code():
    try:
        with APP_INFO.open("rb") as fh: version=str(plistlib.load(fh).get("CFBundleShortVersionString") or "")
        parts=[int(x) for x in re.findall(r"\d+",version)[:3]]
        parts=(parts+[0,0,0])[:3]
        return parts[0]*10000+parts[1]*100+parts[2]
    except Exception:
        return 31400
def common_params():
    u=load_auth(); return {"userId":u["userId"],"token":u["token"],"versionCode":app_version_code(),"tdChannelCode":"Mac","packageName":"com.eve.todolist","appName":APP_NAME}
def post(common,path,query=None,form=None):
    q=dict(common); q.update(query or {}); url=BASE_URL+path+"?"+urllib.parse.urlencode(q)
    req=urllib.request.Request(url,data=urllib.parse.urlencode(form or {}).encode(),method="POST",headers={"Content-Type":"application/x-www-form-urlencoded;charset=UTF-8"})
    with urllib.request.urlopen(req,timeout=30) as res: return json.loads(res.read().decode())
def remote_version(common): return int((post(common,"/todoList/getCurrentVersion").get("data") or {})["maxVersion"])
def db_connect():
    connection=sqlite3.connect(f"file:{DB}?mode=ro",uri=True)
    try:
        connection.execute("PRAGMA schema_version").fetchone()
        return connection
    except sqlite3.OperationalError:
        connection.close()
        if Path(str(DB)+"-wal").exists(): raise
        connection=sqlite3.connect(f"file:{DB}?mode=ro&immutable=1",uri=True)
        connection.execute("PRAGMA schema_version").fetchone()
        return connection
def local_state():
    c=db_connect(); v=int(c.execute("SELECT value FROM meta WHERE key='todosVersion'").fetchone()[0]); u=int(c.execute("SELECT COUNT(*) FROM todos WHERE status<>'sync'").fetchone()[0]); c.close(); return v,u

def app_sync():
    script=r'''const se=Application("System Events"); const before=(se.processes.whose({frontmost:true})[0]||{}).name?.()||""; const p=se.processes.byName("Todo清单");
if(!p.exists()||p.windows.length===0){JSON.stringify({ok:false,reason:"window_unavailable",frontBefore:before,frontAfter:before});} else {const w=p.windows[0],wp=w.position();let buttons=[];function walk(e,d){if(d>12)return;let kids=[];try{kids=e.uiElements()}catch(_){} for(const k of kids){let role="";try{role=k.role()}catch(_){} if(role==="AXButton"){let pos=[];try{pos=k.position()}catch(_){} if(pos.length===2&&pos[0]>=wp[0]+120&&pos[0]<=wp[0]+210&&pos[1]>=wp[1]+45&&pos[1]<=wp[1]+100)buttons.push(k);} walk(k,d+1);}} walk(w,0); if(!buttons.length){JSON.stringify({ok:false,reason:"refresh_not_found",frontBefore:before,frontAfter:before});} else {buttons.sort((a,b)=>a.position()[0]-b.position()[0]);buttons[0].actions.byName("AXPress").perform();delay(.05);const after=(se.processes.whose({frontmost:true})[0]||{}).name?.()||"";JSON.stringify({ok:true,frontBefore:before,frontAfter:after,focusPreserved:before===after});}}'''
    r=subprocess.run(["osascript","-l","JavaScript","-e",script],capture_output=True,text=True,check=False); raw=(r.stdout or r.stderr).strip().splitlines()
    try: data=json.loads(raw[-1]) if raw else {}
    except Exception: data={"ok":False,"reason":"jxa_parse_failed"}
    data["returnCode"]=r.returncode; return data

def wait_convergence(common,timeout=25):
    end=time.time()+timeout; last=None
    while time.time()<end:
        l,u=local_state(); r=remote_version(common); last={"localVersion":l,"remoteVersion":r,"unsyncedRows":u}
        if l==r and u==0:return True,last
        time.sleep(.2)
    return False,last

def preflight(common,cloud_only=False,auto_cloud=False):
    sync=app_sync()
    if sync.get("ok"):
        ok,state=wait_convergence(common)
        if not ok: raise RuntimeError(f"pre-sync did not converge: {state}")
        state["verificationMode"]="cloud+local"
    else:
        l,u=local_state(); r=remote_version(common); state={"localVersion":l,"remoteVersion":r,"unsyncedRows":u}
        automatic=auto_cloud and sync.get("reason")=="window_unavailable"
        if not cloud_only and not automatic: raise RuntimeError(f"Todo sync unavailable; refusing write without --cloud-only: {sync.get('reason')}: {state}")
        if u: raise RuntimeError(f"local unsynced rows={u}")
        if l>r: raise RuntimeError(f"local version is ahead of cloud: {state}")
        state["verificationMode"]="cloud-only"
    if sync.get("frontBefore") and not sync.get("focusPreserved",True): raise RuntimeError("background refresh changed foreground app")
    return sync,state

def snapshot_db(label):
    SNAPSHOT_DIR.mkdir(parents=True,exist_ok=True); p=SNAPSHOT_DIR/f"{dt.datetime.now():%Y%m%d-%H%M%S}-{label}.db"; src=db_connect(); dst=sqlite3.connect(p); src.backup(dst); dst.close(); src.close(); return str(p)
def row_to_payload(row):
    d=dict(zip(COLS,row)); p={KEYMAP[k]:v for k,v in d.items()}; p["complete"]=bool(p.get("complete"));p["delete"]=bool(p.get("delete"));p["reminderTime"]=p.get("reminderTime") or 0;return p
def get_rows(task_id=None,exact=None,include_deleted=False):
    w=[];p=[]
    if task_id:w.append("task_id=?");p.append(task_id)
    if exact is not None:w.append("task_content=?");p.append(exact)
    if not include_deleted:w.append("deleted=0")
    sql=f"SELECT {','.join(COLS)} FROM todos"+(" WHERE "+" AND ".join(w) if w else "")+" ORDER BY create_time DESC";c=db_connect();rows=c.execute(sql,p).fetchall();c.close();return rows
def resolve_rows(args,include_deleted=False):
    rows=get_rows(args.task_id,args.exact,include_deleted)
    if not rows:raise RuntimeError("task not found")
    if len(rows)>1 and not getattr(args,"all_matches",False):raise RuntimeError(f"selector matched {len(rows)} rows; use --task-id or --all-matches: {[r[0] for r in rows]}")
    return rows
def fetch_cloud_delta(common,since): return (post(common,"/todoList/syncGetData",{"syncNum":int(since),"isFirst":"false"}).get("data") or {}).get("list") or []
def merge_cloud(payloads,common,local_version,remote_before):
    if local_version==remote_before:return payloads
    over={str(x.get("taskId")):x for x in fetch_cloud_delta(common,local_version) if x.get("taskId")}
    for p in payloads:
        if str(p["taskId"]) in over:p.update(over[str(p["taskId"])])
    return payloads

def push_verify(common,payloads,previous,expected):
    res=post(common,"/todoList/syncPushData",form={"tasksJson":json.dumps(payloads,ensure_ascii=False,separators=(",",":"))})
    if res.get("ret") is False:raise RuntimeError("server rejected mutation")
    ids={str(x["taskId"]) for x in payloads};found={}
    for _ in range(12):
        for item in fetch_cloud_delta(common,previous):
            if str(item.get("taskId")) in ids:found[str(item["taskId"])]=item
        if ids.issubset(found):break
        time.sleep(.3)
    if not ids.issubset(found):raise RuntimeError(f"cloud verification incomplete: {len(found)}/{len(ids)}")
    for tid,fields in expected.items():
        for k,v in fields.items():
            a=found[str(tid)].get(k);a=bool(a) if isinstance(v,bool) else a
            if a!=v:raise RuntimeError(f"cloud field mismatch {tid} {k}: {a!r} != {v!r}")
    return found

def verify_local(task_ids,expected,remote_after,timeout=25):
    end=time.time()+timeout;last=[];state=None
    names=["task_content","task_describe","complete","deleted","todo_time","day_start","reminder_time","task_sort","standby_int1","status"]
    while time.time()<end:
        l,u=local_state();issues=[];c=db_connect()
        for tid in task_ids:
            row=c.execute("SELECT task_content,task_describe,complete,deleted,todo_time,day_start,reminder_time,task_sort,standby_int1,status FROM todos WHERE task_id=?",(tid,)).fetchone()
            if not row:issues.append({"taskId":tid,"reason":"missing"});continue
            actual=dict(zip(names,row))
            for k,v in expected[tid].items():
                if k in {"complete","deleted"}:actual[k]=bool(actual[k])
                if actual.get(k)!=v:issues.append({"taskId":tid,"field":k,"actual":actual.get(k),"expected":v})
            if actual["status"]!="sync":issues.append({"taskId":tid,"field":"status","actual":actual["status"],"expected":"sync"})
        c.close();state={"localVersion":l,"remoteVersion":remote_after,"unsyncedRows":u};last=issues
        if l==remote_after and u==0 and not issues:return True,state,[]
        time.sleep(.15)
    return False,state,last

def parse_date(v):
    if v is None:return int(dt.datetime.now().astimezone().replace(hour=0,minute=0,second=0,microsecond=0).timestamp()*1000)
    if v.lower() in {"none","no-date","0"}:return 0
    return int(dt.datetime.combine(dt.date.fromisoformat(v),dt.time.min).astimezone().timestamp()*1000)
def parse_datetime(v):
    if v is None or v.lower() in {"none","0"}:return 0
    x=dt.datetime.fromisoformat(v);x=x.astimezone() if x.tzinfo is None else x;return int(x.timestamp()*1000)
def next_sort(day):
    c=db_connect();b=c.execute("SELECT MIN(task_sort),MAX(task_sort) FROM todos WHERE deleted=0 AND day_start=?",(day,)).fetchone();c.close();m=b[0] if b and b[0] is not None else 5000.;v=m-150 if m>600 else m/2;return struct.unpack("f",struct.pack("f",float(v)))[0]

def command_status(args):
    c=common_params();l,u=local_state();r=remote_version(c);s=app_sync() if args.refresh else {"ok":None}
    if args.refresh and s.get("ok"):_,st=wait_convergence(c);l,r,u=st["localVersion"],st["remoteVersion"],st["unsyncedRows"]
    emit({"appSync":s,"localVersion":l,"remoteVersion":r,"unsyncedRows":u,"converged":l==r and u==0})
def command_sync(args):
    c=common_params();s=app_sync()
    if not s.get("ok"):
        l,u=local_state();emit({"verified":False,"appSync":s,"localVersion":l,"remoteVersion":remote_version(c),"unsyncedRows":u},3)
    ok,st=wait_convergence(c,args.timeout);emit({"verified":ok,"appSync":s,**st},0 if ok else 2)
def command_read(args):
    w=["1=1"];p=[]
    if not args.include_deleted:w.append("deleted=0")
    if not args.include_completed:w.append("complete=0")
    if args.query:w.append("task_content LIKE ?");p.append(f"%{args.query}%")
    p.append(args.limit);sql="SELECT task_id,task_content,task_describe,complete,deleted,todo_time,reminder_time,task_sort,standby_int1,status,version FROM todos WHERE "+" AND ".join(w)+" ORDER BY todo_time DESC,task_sort ASC LIMIT ?";c=db_connect();rows=c.execute(sql,p).fetchall();c.close()
    category_names={v:k for k,v in load_categories().items()};tasks=[{"taskId":r[0],"content":r[1],"description":r[2],"complete":bool(r[3]),"deleted":bool(r[4]),"todoTime":r[5],"reminderTime":r[6],"taskSort":r[7],"category":category_names.get(int(r[8] or 0),f"旧分类:{r[8]}"),"status":r[9],"version":r[10]} for r in rows];emit({"count":len(tasks),"tasks":tasks})
def command_categories(args):
    categories=load_categories();emit({"count":len(categories),"categories":[{"name":name,"id":category_id} for name,category_id in categories.items()]})
def mutation_context(args,label,auto_cloud=False):
    STATE_DIR.mkdir(parents=True,exist_ok=True);lock=LOCK_PATH.open("w");fcntl.flock(lock,fcntl.LOCK_EX);c=common_params();sync,state=preflight(c,getattr(args,"cloud_only",False),auto_cloud);return lock,c,sync,state,snapshot_db(label)
def finalize(common,sync_before,snapshot,found,expected):
    rv=remote_version(common);post_sync=app_sync()
    if post_sync.get("ok"):ok,state,issues=verify_local(list(expected),expected,rv)
    else:l,u=local_state();ok=False;state={"localVersion":l,"remoteVersion":rv,"unsyncedRows":u};issues=[{"reason":"window_unavailable"}]
    return {"verified":True,"cloudVerified":len(found),"remoteVersion":rv,"localVerified":ok,"localSyncDeferred":not ok,"localState":state,"localIssues":issues,"preSync":sync_before,"postSync":post_sync,"snapshot":snapshot}

def command_add(args):
    if not args.content.strip():raise RuntimeError("content is empty")
    categories=load_categories()
    if args.category not in categories:raise RuntimeError(f"unknown category: {args.category}; run categories first")
    todo=0 if args.no_date else parse_date(args.date);rem=parse_datetime(args.remind_at)
    if rem and not todo:todo=int(dt.datetime.fromtimestamp(rem/1000).astimezone().replace(hour=0,minute=0,second=0,microsecond=0).timestamp()*1000)
    lock,c,sync,state,snap=mutation_context(args,"add",auto_cloud=True);now=int(time.time()*1000);uid=c["userId"];tid=f'tid_{uid}{"".join(secrets.choice(string.ascii_letters+string.digits) for _ in range(6))}_{now}';cat=categories[args.category]
    payload={"taskId":tid,"userId":uid,"taskContent":args.content,"taskDescribe":args.description,"complete":False,"delete":False,"createTime":now,"updateTime":now,"syncTime":0,"todoTime":todo,"dayStart":todo,"reminderTime":rem,"taskSort":next_sort(todo),"snowAdd":0,"snowAssess":2,"standbyStr1":None,"standbyStr2":None,"standbyStr3":None,"standbyStr4":"","standbyInt1":cat,"status":"add","version":0}
    found=push_verify(c,[payload],state["remoteVersion"],{tid:{"taskContent":args.content,"complete":False,"delete":False,"todoTime":todo,"reminderTime":rem,"standbyInt1":cat}})
    expected={tid:{"task_content":args.content,"complete":False,"deleted":False,"todo_time":todo,"reminder_time":rem,"standby_int1":cat}};result=finalize(c,sync,snap,found,expected);result.update({"operation":"add","taskId":tid,"content":args.content,"category":args.category,"todoTime":todo,"reminderTime":rem,"verificationMode":state["verificationMode"]});emit(result,0 if result["localVerified"] or state["verificationMode"]=="cloud-only" else 4)
def build_changes(args):
    x={}
    if getattr(args,"content",None) is not None:x["taskContent"]=args.content
    if getattr(args,"description",None) is not None:x["taskDescribe"]=args.description
    if getattr(args,"category",None) is not None:
        categories=load_categories()
        if args.category not in categories:raise RuntimeError(f"unknown category: {args.category}; run categories first")
        x["standbyInt1"]=categories[args.category]
    if getattr(args,"date",None) is not None:x["todoTime"]=parse_date(args.date);x["dayStart"]=x["todoTime"]
    if getattr(args,"no_date",False):x["todoTime"]=0;x["dayStart"]=0
    if getattr(args,"remind_at",None) is not None:x["reminderTime"]=parse_datetime(args.remind_at)
    if getattr(args,"sort",None) is not None:x["taskSort"]=float(args.sort)
    if getattr(args,"complete_value",None) is not None:x["complete"]=bool(args.complete_value)
    if getattr(args,"delete_value",None) is not None:x["delete"]=bool(args.delete_value)
    return x
def command_mutate(args):
    lock,c,sync,state,snap=mutation_context(args,args.command,auto_cloud=True);payloads=merge_cloud([row_to_payload(r) for r in resolve_rows(args,args.command=="delete")],c,state["localVersion"],state["remoteVersion"]);changes=build_changes(args)
    if args.command=="delete":changes["delete"]=True
    if not changes:raise RuntimeError("no mutation fields provided")
    active=[];api={};local={};now=int(time.time()*1000)
    for i,p in enumerate(payloads):
        tid=str(p["taskId"]);desired=dict(changes)
        if all(p.get(k)==v for k,v in desired.items()):continue
        p.update(desired);p["updateTime"]=now+i;p["status"]="delete" if p.get("delete") else "update"
        if p.get("delete"):p["deleting"]=True
        active.append(p);api[tid]={k:v for k,v in desired.items() if k!="dayStart"};local[tid]={lk:desired[ak] for lk,ak in LOCAL_EXPECTED_TO_API.items() if ak in desired}
    if not active:emit({"verified":True,"operation":args.command,"alreadyApplied":len(payloads),"snapshot":snap})
    found=push_verify(c,active,state["remoteVersion"],api);result=finalize(c,sync,snap,found,local);result.update({"operation":args.command,"taskIds":list(local),"changedRows":len(active),"verificationMode":state["verificationMode"]});emit(result,0 if result["localVerified"] or state["verificationMode"]=="cloud-only" else 4)
def add_selector(p):
    g=p.add_mutually_exclusive_group(required=True);g.add_argument("--task-id");g.add_argument("--exact");p.add_argument("--all-matches",action="store_true");p.add_argument("--cloud-only",action="store_true")
def build_parser():
    p=argparse.ArgumentParser(description="Safe Todo清单 read/write CLI");s=p.add_subparsers(dest="command",required=True)
    x=s.add_parser("status");x.add_argument("--refresh",action="store_true");x.set_defaults(func=command_status)
    x=s.add_parser("sync");x.add_argument("--timeout",type=int,default=25);x.set_defaults(func=command_sync)
    x=s.add_parser("read");x.add_argument("--query",default="");x.add_argument("--limit",type=int,default=50);x.add_argument("--include-completed",action="store_true");x.add_argument("--include-deleted",action="store_true");x.set_defaults(func=command_read)
    x=s.add_parser("categories");x.set_defaults(func=command_categories)
    x=s.add_parser("add");x.add_argument("--content",required=True);x.add_argument("--description");x.add_argument("--category",default="未分类");x.add_argument("--date");x.add_argument("--no-date",action="store_true");x.add_argument("--remind-at");x.add_argument("--cloud-only",action="store_true");x.set_defaults(func=command_add)
    x=s.add_parser("update");add_selector(x);x.add_argument("--content");x.add_argument("--description");x.add_argument("--category");x.add_argument("--date");x.add_argument("--no-date",action="store_true");x.add_argument("--remind-at");x.add_argument("--sort",type=float);x.set_defaults(func=command_mutate)
    x=s.add_parser("reschedule");add_selector(x);x.add_argument("--date");x.add_argument("--no-date",action="store_true");x.add_argument("--remind-at");x.add_argument("--sort",type=float);x.set_defaults(func=command_mutate)
    x=s.add_parser("complete");add_selector(x);x.set_defaults(func=command_mutate,complete_value=True)
    x=s.add_parser("uncomplete");add_selector(x);x.set_defaults(func=command_mutate,complete_value=False)
    x=s.add_parser("delete");add_selector(x);x.set_defaults(func=command_mutate,delete_value=True)
    return p
def main():
    args=build_parser().parse_args()
    try:args.func(args)
    except SystemExit:raise
    except Exception as e:emit({"verified":False,"error":f"{type(e).__name__}: {e}"},1)
if __name__=="__main__":main()
