export fn fnv1a32(ptr: [*]const u8, len: usize) u32 {
    var h: u32 = 2166136261;
    for (ptr[0..len]) |b| { h ^= b; h *%= 16777619; }
    return h;
}
var scratch: [65537]u32 = undefined;
var in_a: [65536]u16 = undefined;
var in_b: [65536]u16 = undefined;
export fn a_ptr() [*]u16 { return &in_a; }
export fn b_ptr() [*]u16 { return &in_b; }
var in_buf: [2_000_000]u8 = undefined;
export fn buf_ptr() [*]u8 { return &in_buf; }
/// Levenshtein over UTF-16 code units (matches JS string semantics). Lengths <= 65536.
export fn lev16(al: usize, bl: usize) u32 {
    const a = in_a[0..al];
    const b = in_b[0..bl];
    const row = scratch[0 .. bl + 1];
    for (row, 0..) |*c, j| c.* = @intCast(j);
    for (a, 0..) |ca, i| {
        var prev = row[0];
        row[0] = @intCast(i + 1);
        for (b, 0..) |cb, j| {
            const tmp = row[j + 1];
            const cost: u32 = if (ca == cb) 0 else 1;
            row[j + 1] = @min(@min(row[j + 1] + 1, row[j] + 1), prev + cost);
            prev = tmp;
        }
    }
    return row[bl];
}
