import fs from "fs";
const { instance } = await WebAssembly.instantiate(fs.readFileSync("native/wasm.wasm"));
const z = instance.exports; const mem = () => new Uint8Array(z.memory.buffer);
function fnvJs(buf){let h=2166136261;for(const b of buf){h^=b;h=Math.imul(h,16777619)>>>0;}return h>>>0;}
function fnvZ(buf){mem().set(buf,z.buf_ptr());return z.fnv1a32(z.buf_ptr(),buf.length)>>>0;}
function levJs(a,b){const row=Array.from({length:b.length+1},(_,j)=>j);
 for(let i=0;i<a.length;i++){let prev=row[0];row[0]=i+1;for(let j=0;j<b.length;j++){const t=row[j+1];
  row[j+1]=Math.min(row[j+1]+1,row[j]+1,prev+(a.charCodeAt(i)===b.charCodeAt(j)?0:1));prev=t;}}return row[b.length];}
function levZ(a,b){const A=new Uint16Array(z.memory.buffer,z.a_ptr(),a.length),B=new Uint16Array(z.memory.buffer,z.b_ptr(),b.length);
 for(let i=0;i<a.length;i++)A[i]=a.charCodeAt(i);for(let i=0;i<b.length;i++)B[i]=b.charCodeAt(i);return z.lev16(a.length,b.length)>>>0;}
let s=12345;const rnd=()=>(s=(Math.imul(s,1103515245)+12345)>>>0)/2**32;
const rs=(n,al="abcdef")=>Array.from({length:n},()=>al[Math.floor(rnd()*al.length)]).join("");
let bad=0,N=2000;
for(let i=0;i<N;i++){const b=new Uint8Array(Math.floor(rnd()*300));b.forEach((_,k)=>b[k]=Math.floor(rnd()*256));if(fnvJs(b)!==fnvZ(b))bad++;}
console.log(`fnv1a32: ${N} cases, mismatches=${bad}`);
bad=0;const edge=[["",""],["","abc"],["abc",""],["kitten","sitting"]];
for(let i=0;i<N;i++)edge.push([rs(Math.floor(rnd()*60)),rs(Math.floor(rnd()*60))]);
for(const [a,b] of edge)if(levJs(a,b)!==levZ(a,b))bad++;
console.log(`lev (ASCII): ${edge.length} cases, mismatches=${bad}`);
bad=0;const U="é日😀aß";const ucs=[];
for(let i=0;i<1000;i++)ucs.push([rs(Math.floor(rnd()*20),U),rs(Math.floor(rnd()*20),U)]);
// note: emoji are surrogate pairs; JS charCodeAt matches UTF-16 units
for(const [a,b] of ucs)if(levJs(a,b)!==levZ(a,b))bad++;
console.log(`lev (unicode, UTF-16 units): mismatches=${bad} of 1000`);
const med=(f,n=5)=>{const t=[];for(let i=0;i<n;i++){const x=performance.now();f();t.push(performance.now()-x);}t.sort((a,b)=>a-b);return t[n>>1];};
const big=new Uint8Array(1_000_000);big.forEach((_,k)=>big[k]=Math.floor(rnd()*256));
let tj=med(()=>fnvJs(big)),tz=med(()=>fnvZ(big));
console.log(`fnv1a32 1MB: js ${tj.toFixed(2)} ms, wasm ${tz.toFixed(2)} ms, ${(tj/tz).toFixed(1)}x`);
const A=rs(1000),B=rs(1000);tj=med(()=>levJs(A,B));tz=med(()=>levZ(A,B));
console.log(`lev 1000x1000: js ${tj.toFixed(2)} ms, wasm ${tz.toFixed(2)} ms, ${(tj/tz).toFixed(1)}x`);
const words=Array.from({length:20000},()=>rs(8));
tj=med(()=>words.map(w=>levJs("abcdefab",w)));tz=med(()=>words.map(w=>levZ("abcdefab",w)));
console.log(`20k tiny words per-call: js ${tj.toFixed(1)} ms, wasm ${tz.toFixed(1)} ms, ${(tj/tz).toFixed(1)}x`);
