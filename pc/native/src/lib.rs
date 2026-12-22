use std::ffi::c_void;
use std::ptr::null_mut;
use std::sync::atomic::{AtomicPtr, AtomicU32, Ordering};

type Handle = *mut c_void;
type SubclassProc = unsafe extern "system" fn(Handle, u32, usize, isize, usize, usize) -> isize;
type HookProc = unsafe extern "system" fn(i32, usize, isize) -> isize;

const LEVEL_SERVERS: i32 = 1;
const WH_CALLWNDPROC: i32 = 4;
const WH_CBT: i32 = 5;
const HCBT_CREATEWND: i32 = 3;
const WM_SHOWWINDOW: u32 = 0x0018;
const WM_STYLECHANGING: u32 = 0x007C;
const WM_NCDESTROY: u32 = 0x0082;
const GWL_EXSTYLE: i32 = -20;
const WS_EX_TOOLWINDOW: isize = 0x80;
const WS_EX_APPWINDOW: isize = 0x40000;
const WS_EX_NOACTIVATE: isize = 0x0800_0000;
const AWAY: i32 = -16000;

#[repr(C)]
struct CreateStruct {
    params: Handle,
    instance: Handle,
    menu: Handle,
    parent: Handle,
    cy: i32,
    cx: i32,
    y: i32,
    x: i32,
    style: i32,
    name: *const u16,
    class: *const u16,
    ex_style: u32,
}

#[repr(C)]
struct CbtCreate {
    create: *mut CreateStruct,
    after: Handle,
}

#[repr(C)]
struct CallWnd {
    lparam: isize,
    wparam: usize,
    message: u32,
    hwnd: Handle,
}

#[repr(C)]
struct StyleStruct {
    old: u32,
    new: u32,
}

#[repr(C)]
pub struct Initialization {
    minimum: i32,
    userdata: Handle,
    initialize: Option<unsafe extern "C" fn(Handle, i32)>,
    deinitialize: Option<unsafe extern "C" fn(Handle, i32)>,
}

#[link(name = "user32")]
extern "system" {
    fn SetWindowsHookExW(id: i32, proc_: HookProc, module: Handle, thread: u32) -> Handle;
    fn UnhookWindowsHookEx(hook: Handle) -> i32;
    fn CallNextHookEx(hook: Handle, code: i32, wparam: usize, lparam: isize) -> isize;
    fn GetClassNameW(hwnd: Handle, text: *mut u16, max: i32) -> i32;
    fn GetWindowLongPtrW(hwnd: Handle, index: i32) -> isize;
    fn SetWindowLongPtrW(hwnd: Handle, index: i32, value: isize) -> isize;
}

#[link(name = "comctl32")]
extern "system" {
    fn SetWindowSubclass(hwnd: Handle, proc_: SubclassProc, id: usize, data: usize) -> i32;
    fn RemoveWindowSubclass(hwnd: Handle, proc_: SubclassProc, id: usize) -> i32;
    fn DefSubclassProc(hwnd: Handle, message: u32, wparam: usize, lparam: isize) -> isize;
}

#[link(name = "kernel32")]
extern "system" {
    fn GetCurrentThreadId() -> u32;
}

static CBT: AtomicPtr<c_void> = AtomicPtr::new(null_mut());
static CALLS: AtomicPtr<c_void> = AtomicPtr::new(null_mut());
static FIRST: AtomicPtr<c_void> = AtomicPtr::new(null_mut());
static SEEN: AtomicU32 = AtomicU32::new(0);
const WINDOWS: u32 = 2;

unsafe fn is_engine(hwnd: Handle) -> bool {
    let mut text = [0u16; 16];
    let n = GetClassNameW(hwnd, text.as_mut_ptr(), text.len() as i32);
    n == 6 && text[..6].iter().copied().eq("Engine".encode_utf16())
}

unsafe fn release(slot: &AtomicPtr<c_void>) {
    let hook = slot.swap(null_mut(), Ordering::SeqCst);
    if !hook.is_null() {
        UnhookWindowsHookEx(hook);
    }
}

unsafe extern "system" fn on_cbt(code: i32, wparam: usize, lparam: isize) -> isize {
    if code == HCBT_CREATEWND && is_engine(wparam as Handle) {
        let create = (*(lparam as *mut CbtCreate)).create;
        if !create.is_null() {
            (*create).x = AWAY;
            (*create).y = AWAY;
        }
    }
    CallNextHookEx(null_mut(), code, wparam, lparam)
}

unsafe extern "system" fn on_message(hwnd: Handle, message: u32, wparam: usize, lparam: isize, id: usize, _: usize) -> isize {
    if message == WM_NCDESTROY {
        RemoveWindowSubclass(hwnd, on_message, id);
    }
    let result = DefSubclassProc(hwnd, message, wparam, lparam);
    if message == WM_STYLECHANGING && wparam as i32 == GWL_EXSTYLE {
        let style = &mut *(lparam as *mut StyleStruct);
        style.new = (style.new | WS_EX_TOOLWINDOW as u32) & !(WS_EX_APPWINDOW as u32);
    }
    result
}

unsafe extern "system" fn on_call(code: i32, wparam: usize, lparam: isize) -> isize {
    if code >= 0 {
        let call = &*(lparam as *const CallWnd);
        if call.message == WM_SHOWWINDOW && call.wparam != 0 && is_engine(call.hwnd) && FIRST.swap(call.hwnd, Ordering::SeqCst) != call.hwnd {
            SetWindowSubclass(call.hwnd, on_message, 1, 0);
            let style = GetWindowLongPtrW(call.hwnd, GWL_EXSTYLE);
            SetWindowLongPtrW(call.hwnd, GWL_EXSTYLE, (style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE) & !WS_EX_APPWINDOW);
            if SEEN.fetch_add(1, Ordering::SeqCst) + 1 >= WINDOWS {
                release(&CBT);
                release(&CALLS);
            }
        }
    }
    CallNextHookEx(null_mut(), code, wparam, lparam)
}

unsafe extern "C" fn initialize(_: Handle, level: i32) {
    if level != LEVEL_SERVERS || std::env::args().any(|a| a == "--headless" || a == "--editor" || a == "-e" || a == "--import") {
        return;
    }
    let thread = GetCurrentThreadId();
    CBT.store(SetWindowsHookExW(WH_CBT, on_cbt, null_mut(), thread), Ordering::SeqCst);
    CALLS.store(SetWindowsHookExW(WH_CALLWNDPROC, on_call, null_mut(), thread), Ordering::SeqCst);
}

unsafe extern "C" fn deinitialize(_: Handle, level: i32) {
    if level == LEVEL_SERVERS {
        release(&CBT);
        release(&CALLS);
    }
}

#[no_mangle]
pub unsafe extern "C" fn sapo_arranque_init(_: Handle, _: Handle, out: *mut Initialization) -> u8 {
    (*out).minimum = LEVEL_SERVERS;
    (*out).userdata = null_mut();
    (*out).initialize = Some(initialize);
    (*out).deinitialize = Some(deinitialize);
    1
}
