#!/bin/bash
python3 -c "
import os,signal
me=os.getpid()
for pid in filter(str.isdigit, os.listdir('/proc')):
    try: cmd=open(f'/proc/{pid}/cmdline','rb').read().decode(errors='ignore')
    except OSError: continue
    if 'stub_srv.py' in cmd and int(pid)!=me and 'python' in cmd and 'import os' not in cmd:
        try: os.kill(int(pid),signal.SIGKILL)
        except OSError: pass
" ; sleep 0.5; PYTHONPATH=/tmp/stub2 python3 $4 >/dev/null
(PYTHONPATH=/tmp/stub2 python3 /tmp/stub_srv.py > /tmp/stub.log 2>&1 &); sleep 2.5
NODE_PATH=$(npm root -g) timeout ${3:-200} node /tmp/$1 > /tmp/r_$1.txt 2>&1
echo "$2: $(grep -c '^  OK' /tmp/r_$1.txt) OK, $(grep -c 'FALHA' /tmp/r_$1.txt) falhas"
