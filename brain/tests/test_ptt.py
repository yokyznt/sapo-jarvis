from sapo.voice.ptt import Ptt, WinKeys, is_forbidden, key_code


def test_key_names_map_to_virtual_keys():
    assert key_code("F1") == 0x70 and key_code("f9") == 0x78 and key_code("F24") == 0x87
    assert key_code("a") == 0x41 and key_code("Z") == 0x5A and key_code("5") == 0x35
    assert key_code("Alt derecho") == 0xA5 and key_code("ralt") == 0xA5
    assert key_code("XBUTTON1") == 0x05 and key_code("xbutton2") == 0x06
    assert key_code("F25") is None and key_code("") is None and key_code("hola") is None


def test_combos_and_ctrl_shift_space_are_rejected():
    assert key_code("ctrl+shift+space") is None and key_code("space") is None
    assert is_forbidden("Ctrl+Shift+Space") and is_forbidden("space") and not is_forbidden("F9")


def test_poll_reads_the_configured_key():
    down = set()
    asked = []

    def read(code):
        asked.append(code)
        return code in down

    name = ["F9"]
    ptt = Ptt(lambda: name[0], read=read)
    assert not ptt.poll() and not ptt.pressed()
    down.add(0x78)
    assert ptt.poll() and ptt.pressed()
    name[0] = "xbutton1"
    assert not ptt.poll() and asked[-1] == 0x05
    down.add(0x05)
    assert ptt.poll()
    name[0] = "ctrl+shift+space"
    assert not ptt.poll() and asked[-1] == 0x05 and not ptt.pressed()


def test_poll_survives_reader_errors():
    def boom(code):
        raise OSError("x")

    ptt = Ptt(lambda: "F9", read=boom)
    assert not ptt.poll()


def test_thread_loop_polls_at_interval_until_stopped():
    ticks = []

    def sleep(seconds):
        ticks.append(seconds)
        if len(ticks) >= 3:
            ptt.stop_flag.set()

    ptt = Ptt(lambda: "F9", read=lambda c: True, interval=0.03, sleep=sleep)
    ptt.run()
    assert ticks == [0.03, 0.03, 0.03]


def test_win_keys_reads_high_bit():
    class U:
        def GetAsyncKeyState(self, code):
            return -32768 if code == 0x78 else 1

    keys = WinKeys(U())
    assert keys(0x78) and not keys(0x79)
