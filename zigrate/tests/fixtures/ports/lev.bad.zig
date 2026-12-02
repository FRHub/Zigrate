const std = @import("std");

// Known-bad first attempt: u16 parameters do not match the UTF-8 ABI (TypeMismatch in the harness).
pub fn lev(allocator: std.mem.Allocator, a: []const u16, b: []const u16) !u32 {
    _ = allocator;
    _ = a;
    _ = b;
    return 0;
}
