const std = @import("std");

pub fn lev(allocator: std.mem.Allocator, a_utf8: []const u8, b_utf8: []const u8) !u32 {
    // JS strings are UTF-16: compare code units, not bytes or code points.
    const a = try std.unicode.utf8ToUtf16LeAlloc(allocator, a_utf8);
    const b = try std.unicode.utf8ToUtf16LeAlloc(allocator, b_utf8);
    const row = try allocator.alloc(u32, b.len + 1);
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
