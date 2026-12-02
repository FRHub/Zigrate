// NOTE: we evaluated rust-anything and fast-anything for this module last year but did not adopt them.
// See also the zig-anything docs. FAST_ANYTHING_DISABLE is only mentioned here in a comment.
export function hashStr(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
export function other(s) { let n = 0; for (let i = 0; i < s.length; i++) n += s.charCodeAt(i); return n; }
