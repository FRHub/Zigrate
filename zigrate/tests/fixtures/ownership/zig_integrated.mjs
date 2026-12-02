import { lev } from '../zig-port/lev/bridge/index.mjs'; // zig-anything integrate: runs the Zig port; the original is left in place as lev__original
function lev__original(a, b) { return a.length + b.length; }
export function untouched(a) { return a * 2; }
