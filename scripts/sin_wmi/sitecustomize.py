import platform


def _no_wmi(*_args):
    raise OSError("wmi")


platform._wmi_query = _no_wmi
