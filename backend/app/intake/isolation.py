"""Linux-only restrictions installed in the single-threaded parser child."""

import asyncio
import ctypes
import errno
import resource

# No path operations, network, process creation, exec, ptrace or signalling.
# Only stdio and (for model validation) the already open input survive exec.
_ALLOWED = (
    "read write close lseek fstat brk mmap mremap mprotect munmap madvise futex "
    "rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack clock_gettime getpid "
    "gettid getrandom exit exit_group"
).split()


def confine() -> None:
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.restype = None
    # libseccomp sets no_new_privs by default. Never parse after setup failure.
    context = lib.seccomp_init(0x00050000 | errno.EPERM)
    if not context:
        raise RuntimeError("Parser sandbox unavailable")
    try:
        for name in _ALLOWED:
            number = lib.seccomp_syscall_resolve_name(name.encode("ascii"))
            if number < 0 or lib.seccomp_rule_add(context, 0x7FFF0000, number, 0):
                raise RuntimeError("Parser sandbox rule unavailable")
        if lib.seccomp_load(context):
            raise RuntimeError("Parser sandbox unavailable")
    finally:
        lib.seccomp_release(context)


async def bounded_output(
    child: asyncio.subprocess.Process, limit: int, timeout: float, data: bytes = b""
) -> bytes:
    """Bound pipe reads even if a damaged parser never closes stdout."""
    assert child.stdout is not None
    try:
        async with asyncio.timeout(timeout):
            if child.stdin is not None:
                child.stdin.write(data)
                child.stdin.close()
            try:
                await child.stdout.readexactly(limit + 1)
            except asyncio.IncompleteReadError as done:
                await child.wait()
                return done.partial
            raise ValueError("Parser output limit exceeded")
    finally:
        if child.returncode is None:
            try:
                child.kill()
            except ProcessLookupError:
                pass
            # Drain a paused StreamReader after termination so wait can complete.
            while await child.stdout.read(65536):
                pass
            await child.wait()
