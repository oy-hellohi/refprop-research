"""Strict single-component interface to the local Windows REFPROP 9.1 DLL."""

import ctypes as ct
import hashlib
import math
import os
from pathlib import Path
import struct
import threading
import unicodedata

def installation():
    value = os.environ.get("RPPREFIX")
    if not value or not Path(value).is_absolute() or not value.isascii():
        raise ValueError("Set RPPREFIX to the absolute ASCII path of your trusted REFPROP 9.1 installation")
    root = Path(value).resolve()
    if not (root / "REFPRP64.DLL").is_file() or not (root / "fluids/HMX.BNC").is_file():
        raise FileNotFoundError("Incomplete REFPROP installation at RPPREFIX")
    return root


_ROOT = installation()
_FLUIDS = _ROOT / "fluids"
_DLL = _ROOT / "REFPRP64.DLL"
_HMX = _FLUIDS / "HMX.BNC"
_D = ct.c_double
_I = ct.c_int32
_DP = ct.POINTER(_D)
_IP = ct.POINTER(_I)
_CHAR = ct.POINTER(ct.c_char)
_COMP = _D * 20
_REF_CODES = {"DEF", "NBP", "ASH", "IIR"}
_ENGINE_LOCK = threading.Lock()


class RefpropError(ValueError):
    """Invalid state, model limit or REFPROP error."""


def _fluid_files():
    return {path.stem.upper(): path for path in _FLUIDS.glob("*.FLD")}


def _fluid_key(value):
    return "".join(character for character in unicodedata.normalize("NFKC", value).upper() if character.isalnum())


def _resolve_fluid(fluid):
    name = fluid.strip().upper().removesuffix(".FLD")
    paths = _fluid_files()
    if name in paths:
        return paths[name]
    key = _fluid_key(name)
    if key and not name.startswith(("-", "+")):
        stems = [path for stem, path in paths.items() if _fluid_key(stem) == key]
        if len(stems) == 1:
            return stems[0]
        if not stems:
            matches = []
            for path in paths.values():
                with path.open(encoding="latin-1") as source:
                    labels = [source.readline().partition("!")[0] for _ in range(5)]
                if key in map(_fluid_key, labels):
                    matches.append(path)
            if len(matches) == 1:
                return matches[0]
            stems = matches
        if stems:
            raise RefpropError(f"Ambiguous fluid {fluid!r}: {', '.join(p.stem for p in stems)}")
    raise RefpropError(f"No installed FLD file for {fluid!r}")


def catalog():
    """Return installed FLD stems in sorted order."""
    return tuple(sorted(_fluid_files()))


def _character(value, length):
    if len(value) > length:
        raise RefpropError("REFPROP character argument exceeds its ABI width")
    return ct.create_string_buffer(value.ljust(length, b" "), length + 1)


def _checked(value, name, *, positive=False):
    if not math.isfinite(value) or (positive and value <= 0.0):
        raise RefpropError(f"Invalid {name}={value!r}")
    return value


def _evidence(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _default_reference(path):
    for line in path.read_text(encoding="latin-1").splitlines()[:20]:
        value, _, description = line.partition("!")
        if "default reference state" in description.casefold():
            reference = value.strip().upper()
            if reference in {"NBP", "ASH", "IIR", "OTH", "OT0"}:
                return reference
    raise RefpropError(f"Cannot identify the default reference state in {path.name}")


class Engine:
    """Run one fluid and reference state per process, using SI mass units."""

    _owner_pid = None

    def __init__(self, fluid, ref="DEF"):
        if os.name != "nt" or struct.calcsize("P") != 8:
            raise RefpropError("REFPROP 9.1 requires 64-bit Windows Python")
        path = _resolve_fluid(fluid)
        ref = ref.strip().upper()
        if ref not in _REF_CODES:
            raise RefpropError(f"Unsupported reference state {ref!r}; use DEF, IIR, NBP or ASH")
        actual_ref = _default_reference(path) if ref == "DEF" else ref
        evidence = {key: _evidence(target) for key, target in
                    (("dll", _DLL), ("fluid_file", path), ("hmx", _HMX))}

        with _ENGINE_LOCK:
            pid = os.getpid()
            if Engine._owner_pid == pid:
                raise RefpropError("Start a separate process for a second REFPROP engine")
            self._dll = ct.WinDLL(str(_DLL))
            self._bind()
            self._z = _COMP(1.0)
            version = _character(b"", 255)
            self._version(version, 255)
            version_text = version.raw.split(b"\0", 1)[0].decode("ascii").strip()
            if version_text != "9.1":
                raise RefpropError(f"Unexpected REFPROP version {version_text!r}")
            self._setpath(_character(str(_ROOT).encode("ascii"), 255), 255)
            self._invoke(
                self._setup, ct.byref(_I(1)), _character(str(path).encode("ascii"), 10000),
                _character(str(_HMX).encode("ascii"), 255), _character(ref.encode("ascii"), 3),
                lengths=(10000, 255, 3, 255),
            )
            mass, tc, pc, dc = _D(), _D(), _D(), _D()
            self._wmol(self._z, ct.byref(mass))
            self._invoke(self._crit, self._z, ct.byref(tc), ct.byref(pc), ct.byref(dc))
            self._mass = _checked(mass.value, "molar mass", positive=True)
            self._tc = _checked(tc.value, "critical temperature", positive=True)
            self._pc = _checked(pc.value, "critical pressure", positive=True) * 1000.0
            self._tmin, self._tmax, self._dmax, self._pmax = self._model_limits(b"EOS")
            self.info = {
                "fluid": path.stem, "ref": actual_ref, "ref_requested": ref,
                "M_g_mol": self._mass, "Tc_K": self._tc, "Pc_Pa": self._pc,
                "version": version_text,
                **evidence,
            }
            Engine._owner_pid = pid

    def _bind(self):
        # Fixed-width Fortran strings carry trailing lengths passed by value.
        def bind(name, *arguments):
            routine = getattr(self._dll, name)
            routine.argtypes = arguments
            routine.restype = None
            return routine

        self._version = bind("RPVersion", _CHAR, _I)
        self._setpath = bind("SETPATHdll", _CHAR, _I)
        self._setup = bind("SETUPdll", _IP, _CHAR, _CHAR, _CHAR, _IP, _CHAR, *([_I] * 4))
        self._wmol = bind("WMOLdll", _DP, _DP)
        self._crit = bind("CRITPdll", *([_DP] * 4), _IP, _CHAR, _I)
        self._limits = bind("LIMITSdll", _CHAR, *([_DP] * 5), _I)
        self._flash_ph = bind("PHFLSHdll", *([_DP] * 15), _IP, _CHAR, _I)

    @staticmethod
    def _invoke(routine, *arguments, lengths=(255,)):
        code = _I()
        error = _character(b"", 255)
        routine(*arguments, ct.byref(code), error, *lengths)
        if code.value:
            message = error.raw.split(b"\0", 1)[0].decode("ascii", "replace").strip()
            raise RefpropError(f"{routine.__name__} ierr={code.value}: {message}")

    def _model_limits(self, model):
        values = [_D() for _ in range(4)]
        self._limits(_character(model, 3), self._z, *map(ct.byref, values), 3)
        bounds = tuple(value.value for value in values)
        if model != b"EOS" and bounds == (300.0, 300.0, 0.0, 0.0):
            return None
        return tuple(_checked(bound, f"{model.decode()} bound", positive=True) for bound in bounds)

    @staticmethod
    def _check_limits(model, limits, p, t=None, density=None):
        tmin, tmax, dmax, pmax = limits
        if (p > pmax * 1000.0 or (t is not None and not tmin <= t <= tmax)
                or (density is not None and density > dmax)):
            raise RefpropError(f"Outside {model} limits at p={p} Pa, T={t} K, D={density} mol/L")


    def calculate(self, p_Pa, h_Jkg, *, experimental=False, diameter=None, flux=None, htc=None):
        """One PH flash. Transport properties are opt-in."""
        _checked(p_Pa, "absolute pressure (Pa)", positive=True)
        _checked(h_Jkg, "enthalpy (J/kg)")
        p, h = _D(p_Pa / 1000), _D(h_Jkg * self._mass / 1000)
        t, d, dl, dv, quality, u, entropy, cv, cp, speed = (_D() for _ in range(10))
        with _ENGINE_LOCK:
            self._invoke(self._flash_ph, ct.byref(p), ct.byref(h), self._z,
                         *map(ct.byref,(t,d,dl,dv)), _COMP(), _COMP(),
                         *map(ct.byref,(quality,u,entropy,cv,cp,speed)))
        if 0 <= _checked(quality.value, "quality") <= 1:
            raise RefpropError("two-phase or saturated state")
        self._check_limits("EOS",(self._tmin,self._tmax,self._dmax,self._pmax),p_Pa,t.value,d.value)
        result = {"Tb_K": _checked(t.value, "Tb (K)", positive=True)}
        if not experimental:
            return result
        result["status"] = "experimental: derived quantities not verified by author"
        try:
            result.update(self._derived(t, d, cp, diameter, flux, htc))
        except (ValueError, ArithmeticError) as exc:
            result["error"] = str(exc)
        return result

    def _derived(self, t, d, cp, diameter, flux, htc):
        for value, label in [(diameter, "diameter"), (flux, "mass flux"), (htc, "HTC")]:
            if value is not None:
                _checked(value, label, positive=True)
        if diameter is None and (flux is not None or htc is not None):
            raise ValueError("Provide diameter in m")
        tr = self._dll.TRNPRPdll
        tr.argtypes = [_DP] * 5 + [_IP, _CHAR, _I]
        tr.restype = None
        eta, k = _D(), _D()
        with _ENGINE_LOCK:
            self._invoke(tr, ct.byref(t), ct.byref(d), self._z, ct.byref(eta), ct.byref(k))
        mu = _checked(eta.value * 1e-6, "viscosity", positive=True)
        lam = _checked(k.value, "conductivity", positive=True)
        c = _checked(cp.value * 1000 / self._mass, "cp", positive=True)
        out = dict(mu_Pa_s=mu, k_W_mK=lam, cp_J_kgK=c, Pr=c*mu/lam)
        if flux is not None:
            out["Re"] = flux*diameter/mu
        if htc is not None:
            out["Nu"] = htc*diameter/lam
        for key, value in out.items():
            _checked(value, key, positive=True)
        return out
