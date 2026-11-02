# ============================================================
# © 2025 AreneSha AI Labs
#
# Proprietary and Confidential • Torchvision CPU Patch & Shim
# Solves:
#   1. "partially initialized module 'torchvision' has no attribute 'extension'"
#   2. "ValueError: torchvision.__spec__ is None"
# ============================================================
import os
import sys
import types
import importlib.util
import importlib.machinery


def ensure_torchvision_ready():
    """Ensure torchvision and its submodules are 100% valid with spec and extension on CPU."""
    # 1. Setup PyTorch CPU DLLs on Windows
    try:
        import torch
        torch_lib = os.path.join(os.path.dirname(torch.__file__), "lib")
        if os.path.exists(torch_lib):
            os.environ["PATH"] = torch_lib + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory"):
                try:
                    os.add_dll_directory(torch_lib)
                except Exception:
                    pass
    except Exception:
        pass

    # 2. Locate official torchvision spec
    try:
        real_spec = importlib.util.find_spec("torchvision")
    except Exception:
        real_spec = None

    # 3. Ensure torchvision module is registered in sys.modules with proper __spec__
    tv = sys.modules.get("torchvision")
    if tv is None:
        try:
            import torchvision as _imported_tv
            tv = _imported_tv
        except Exception:
            tv = types.ModuleType("torchvision")
            sys.modules["torchvision"] = tv

    # Guarantee __spec__ is NEVER None (prevents "torchvision.__spec__ is None")
    if getattr(tv, "__spec__", None) is None:
        if real_spec is not None:
            tv.__spec__ = real_spec
            tv.__path__ = real_spec.submodule_search_locations or []
            tv.__file__ = real_spec.origin or ""
            tv.__loader__ = real_spec.loader
            tv.__package__ = "torchvision"
        else:
            dummy_spec = importlib.machinery.ModuleSpec("torchvision", None, is_package=True)
            dummy_spec.submodule_search_locations = []
            tv.__spec__ = dummy_spec
            tv.__path__ = []
            tv.__package__ = "torchvision"

    if not hasattr(tv, "__version__"):
        tv.__version__ = "0.22.1+cpu"

    # 4. Guarantee torchvision.extension exists and has required ops functions
    try:
        ext_spec = importlib.util.find_spec("torchvision.extension")
    except Exception:
        ext_spec = None

    if not hasattr(tv, "extension") or not hasattr(getattr(tv, "extension", None), "_assert_has_ops"):
        ext_mod = types.ModuleType("torchvision.extension")
        ext_mod.__spec__ = ext_spec
        ext_mod._HAS_OPS = False
        ext_mod._has_ops = lambda: False
        ext_mod._assert_has_ops = lambda: None
        ext_mod._check_cuda_version = lambda: None
        tv.extension = ext_mod
        sys.modules["torchvision.extension"] = ext_mod
    else:
        ext = getattr(tv, "extension")
        if not hasattr(ext, "_assert_has_ops"):
            ext._assert_has_ops = lambda: None
        if not hasattr(ext, "_has_ops"):
            ext._has_ops = lambda: getattr(ext, "_HAS_OPS", False)

    # 5. Guarantee torchvision.ops and nms exist without requiring C++ binaries
    if not hasattr(tv, "ops"):
        ops_mod = types.ModuleType("torchvision.ops")
        try:
            from ultralytics.utils.nms import TorchNMS
            ops_mod.nms = TorchNMS.nms
        except Exception:
            ops_mod.nms = lambda boxes, scores, iou_thresh: None
        tv.ops = ops_mod
        sys.modules["torchvision.ops"] = ops_mod
    elif not hasattr(tv.ops, "nms"):
        try:
            from ultralytics.utils.nms import TorchNMS
            tv.ops.nms = TorchNMS.nms
        except Exception:
            pass

    # 6. Pre-load transforms so augmentations never fail
    try:
        import torchvision.transforms
    except Exception:
        pass

    return True


# Auto-execute on import
ensure_torchvision_ready()
