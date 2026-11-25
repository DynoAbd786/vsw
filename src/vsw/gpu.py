"""Choice of Warp device."""
import warp as wp

_initialised = False


def default_device() -> str:
    """'cuda:0' when a CUDA device is present, else 'cpu'."""
    global _initialised
    if not _initialised:
        wp.config.quiet = True
        wp.init()
        _initialised = True
    return "cuda:0" if wp.get_cuda_device_count() > 0 else "cpu"
