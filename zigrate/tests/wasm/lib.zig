const std = @import("std");

/// FNV-1a 32-bit, wrapping arithmetic to match the Python mask semantics.
export fn fnv1a32(ptr: [*]const u8, len: usize) u32 {
    var h: u32 = 2166136261;
    for (ptr[0..len]) |b| {
        h ^= b;
        h *%= 16777619;
    }
    return h;
}

fn levGeneric(comptime T: type, a: []const T, b: []const T) u32 {
    const alloc = std.heap.c_allocator;
    const row = alloc.alloc(u32, b.len + 1) catch return 0xFFFFFFFF;
    defer alloc.free(row);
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
    return row[b.len];
}

export fn lev(a_ptr: [*]const u8, a_len: usize, b_ptr: [*]const u8, b_len: usize) u32 {
    return levGeneric(u8, a_ptr[0..a_len], b_ptr[0..b_len]);
}

/// Code-point version (Python str / JS code points), inputs are UTF-32 arrays.
export fn lev32(a_ptr: [*]const u32, a_len: usize, b_ptr: [*]const u32, b_len: usize) u32 {
    return levGeneric(u32, a_ptr[0..a_len], b_ptr[0..b_len]);
}

/// Batch: distance of `query` against n packed strings (offsets array has n+1 entries).
export fn lev_batch(q_ptr: [*]const u8, q_len: usize, data: [*]const u8, offs: [*]const u32, n: usize, out: [*]u32) void {
    for (0..n) |i| {
        const s = offs[i];
        const e = offs[i + 1];
        out[i] = lev(q_ptr, q_len, data + s, e - s);
    }
}
