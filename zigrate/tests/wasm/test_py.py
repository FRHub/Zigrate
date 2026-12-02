import ctypes, random, sys, time, statistics, struct
from pathlib import Path

_LIB_NAME = {"win32": "lib.dll", "darwin": "liblib.dylib"}.get(sys.platform, "liblib.so")
lib = ctypes.CDLL(str(Path(__file__).resolve().parent / "native" / _LIB_NAME))
lib.fnv1a32.argtypes=[ctypes.c_char_p, ctypes.c_size_t]; lib.fnv1a32.restype=ctypes.c_uint32
lib.lev.argtypes=[ctypes.c_char_p,ctypes.c_size_t,ctypes.c_char_p,ctypes.c_size_t]; lib.lev.restype=ctypes.c_uint32
lib.lev32.argtypes=[ctypes.c_char_p,ctypes.c_size_t,ctypes.c_char_p,ctypes.c_size_t]; lib.lev32.restype=ctypes.c_uint32
lib.lev_batch.argtypes=[ctypes.c_char_p,ctypes.c_size_t,ctypes.c_char_p,ctypes.c_char_p,ctypes.c_size_t,ctypes.c_char_p]

# originals
def fnv_py(b):
    h=2166136261
    for x in b:
        h^=x; h=(h*16777619)&0xFFFFFFFF
    return h
def lev_py(a,b):
    row=list(range(len(b)+1))
    for i,ca in enumerate(a):
        prev=row[0]; row[0]=i+1
        for j,cb in enumerate(b):
            tmp=row[j+1]
            row[j+1]=min(row[j+1]+1,row[j]+1,prev+(ca!=cb))
            prev=tmp
    return row[len(b)]

# wrappers
def fnv_z(b): return lib.fnv1a32(b,len(b))
def lev_z_bytes(a,b): return lib.lev(a.encode(),len(a.encode()),b.encode(),len(b.encode()))
def lev_z_cp(a,b):
    ea=a.encode('utf-32-le'); eb=b.encode('utf-32-le')
    return lib.lev32(ea,len(a),eb,len(b))

random.seed(1234)
# 1) differential: fnv
fails=0
cases=[b"",b"a",b"\x00",b"\xff"*1000]+[bytes(random.randrange(256) for _ in range(random.randrange(0,300))) for _ in range(2000)]
for c in cases:
    if fnv_py(c)!=fnv_z(c): fails+=1
print(f"fnv1a32: {len(cases)} cases, mismatches={fails}")

# 2) differential: lev, ASCII
alpha="abcdef"
def rs(n,al=alpha): return "".join(random.choice(al) for _ in range(n))
cases=[("",""),("","abc"),("abc",""),("kitten","sitting")]+[(rs(random.randrange(0,60)),rs(random.randrange(0,60))) for _ in range(2000)]
print("lev (ASCII): mismatches =", sum(lev_py(a,b)!=lev_z_bytes(a,b) for a,b in cases), "of", len(cases))

# 3) unicode drift
uni=["é","日","😀","a","ß"]
ucases=[(rs(random.randrange(0,20),"".join(uni)),rs(random.randrange(0,20),"".join(uni))) for _ in range(1000)]
print("lev UTF-8 bytes version vs Python str: mismatches =", sum(lev_py(a,b)!=lev_z_bytes(a,b) for a,b in ucases), "of", len(ucases), "(expected drift)")
print("lev code-point version vs Python str: mismatches =", sum(lev_py(a,b)!=lev_z_cp(a,b) for a,b in ucases), "of", len(ucases))

# 4) benchmarks
def bench(f,n=5):
    ts=[]
    for _ in range(n):
        t=time.perf_counter(); f(); ts.append(time.perf_counter()-t)
    return statistics.median(ts)

data=bytes(random.randrange(256) for _ in range(1_000_000))
tp=bench(lambda: fnv_py(data),3); tz=bench(lambda: fnv_z(data))
print(f"fnv1a32 1MB: py {tp*1000:.1f} ms, zig {tz*1000:.3f} ms, speedup {tp/tz:.0f}x")

A=rs(1000); B=rs(1000)
tp=bench(lambda: lev_py(A,B),3); tz=bench(lambda: lev_z_bytes(A,B))
print(f"lev 1000x1000: py {tp*1000:.0f} ms, zig {tz*1000:.2f} ms, speedup {tp/tz:.0f}x")

# tiny strings, per-call vs batch (boundary cost)
words=[rs(8) for _ in range(20000)]; q="abcdefab"
tp=bench(lambda:[lev_py(q,w) for w in words],3)
tz_call=bench(lambda:[lev_z_bytes(q,w) for w in words])
enc=[w.encode() for w in words]; data=b"".join(enc)
offs=[0]
for e in enc: offs.append(offs[-1]+len(e))
offs_b=struct.pack(f"{len(offs)}I",*offs); out=ctypes.create_string_buffer(4*len(words))
qb=q.encode()
def batch():
    lib.lev_batch(qb,len(qb),data,offs_b,len(words),out)
tz_batch=bench(batch)
res=struct.unpack(f"{len(words)}I",out.raw)
ok=all(res[i]==lev_py(q,words[i]) for i in range(len(words)))
print(f"20k tiny words: py {tp*1000:.0f} ms | zig per-call {tz_call*1000:.0f} ms ({tp/tz_call:.1f}x) | zig batch {tz_batch*1000:.2f} ms ({tp/tz_batch:.0f}x) | batch correct={ok}")
