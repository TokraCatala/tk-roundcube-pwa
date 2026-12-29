#!/usr/bin/env python3
"""A pretend mail-sending server for the lab: notes who signs in and from where."""
import base64
import socketserver
class H(socketserver.StreamRequestHandler):
    def handle(s):
        w=lambda t:(s.wfile.write((t+'\r\n').encode()), s.wfile.flush()); w('220 lab'); log=open('/tmp/pwa-lab/smtp.log','a'); data=False
        for line in s.rfile:
            l=line.decode(errors='replace').rstrip('\r\n'); u=l.upper()
            if data:
                if l=='.': data=False; w('250 ok')
                elif l.startswith(('From:','Subject:')): log.write(l+'\n'); log.flush()
            elif u.startswith('EHLO'): w('250-lab'); w('250 AUTH PLAIN')
            elif u.startswith('AUTH PLAIN'):
                t=l[11:]
                if not t: w('334 '); t=s.rfile.readline().decode().strip()
                user=base64.b64decode(t).split(b'\0')[1].decode(); log.write(f'from={s.client_address[0]} auth={user}\n'); log.flush(); w('235 ok')
            elif u=='DATA': data=True; w('354 go')
            elif u=='QUIT': w('221 bye'); return
            else: w('250 ok')
socketserver.ThreadingTCPServer.allow_reuse_address=True
socketserver.ThreadingTCPServer(('0.0.0.0', 10025),H).serve_forever()
