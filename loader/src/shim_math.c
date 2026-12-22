// libm. SysV wrappers are required even for pure double functions: Microsoft-ABI callees may use the
// 32-byte shadow space that SysV callers do not reserve.
#include "common.h"
#include <math.h>

#define D1(n) static SYSV double sh_##n(double x) { return n(x); }
#define F1(n) static SYSV float sh_##n(float x) { return n(x); }
#define D2(n) static SYSV double sh_##n(double x, double y) { return n(x, y); }
#define F2(n) static SYSV float sh_##n(float x, float y) { return n(x, y); }

D1(acos) D1(acosh) D1(asin) D1(asinh) D1(atan) D1(atanh) D1(cbrt) D1(cos) D1(cosh) D1(erf) D1(erfc) D1(exp)
D1(exp2) D1(expm1) D1(fabs) D1(log) D1(log10) D1(log1p) D1(log2) D1(sin) D1(sinh) D1(sqrt) D1(tan) D1(tanh)
F1(acosf) F1(asinf) F1(atanf) F1(cosf) F1(coshf) F1(erfcf) F1(erff) F1(exp2f) F1(expf) F1(log10f) F1(logf)
F1(sinf) F1(sinhf) F1(tanf) F1(tanhf)
D2(atan2) D2(copysign) D2(fmod) D2(hypot) D2(nextafter) D2(pow)
F2(atan2f) F2(fmodf) F2(powf) F2(remainderf)

static SYSV double sh_frexp(double x, int *e) { return frexp(x, e); }
static SYSV double sh_ldexp(double x, int e) { return ldexp(x, e); }
static SYSV float sh_ldexpf(float x, int e) { return ldexpf(x, e); }
static SYSV double sh_modf(double x, double *i) { return modf(x, i); }
static SYSV float sh_modff(float x, float *i) { return modff(x, i); }
static SYSV void sh_sincos(double x, double *s, double *c) { *s = sin(x); *c = cos(x); }
static SYSV void sh_sincosf(float x, float *s, float *c) { *s = sinf(x); *c = cosf(x); }
static SYSV float sh_nanf(const char *t) { return nanf(""); }

const shim_entry shims_math[] = {
    SHIM(acos), SHIM(acosh), SHIM(asin), SHIM(asinh), SHIM(atan), SHIM(atanh), SHIM(cbrt), SHIM(cos), SHIM(cosh),
    SHIM(erf), SHIM(erfc), SHIM(exp), SHIM(exp2), SHIM(expm1), SHIM(fabs), SHIM(log), SHIM(log10), SHIM(log1p),
    SHIM(log2), SHIM(sin), SHIM(sinh), SHIM(sqrt), SHIM(tan), SHIM(tanh),
    SHIM(acosf), SHIM(asinf), SHIM(atanf), SHIM(cosf), SHIM(coshf), SHIM(erfcf), SHIM(erff), SHIM(exp2f),
    SHIM(expf), SHIM(log10f), SHIM(logf), SHIM(sinf), SHIM(sinhf), SHIM(tanf), SHIM(tanhf),
    SHIM(atan2), SHIM(copysign), SHIM(fmod), SHIM(hypot), SHIM(nextafter), SHIM(pow),
    SHIM(atan2f), SHIM(fmodf), SHIM(powf), SHIM(remainderf),
    SHIM(frexp), SHIM(ldexp), SHIM(ldexpf), SHIM(modf), SHIM(modff), SHIM(sincos), SHIM(sincosf), SHIM(nanf),
    { 0 }
};
