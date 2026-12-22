// Fake JNI: JNIEnv (233 functions) + JavaVM over a tiny object model.
// Unknown Java methods return neutral values and are logged, so the log drives what to implement next.
#include "jni.h"
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>

void *stub_make_func(const char *lib, const char *name);

static SRWLOCK g_lock = SRWLOCK_INIT;
static jclass_s *g_classes;
static jmeth *g_methods;
static jfield *g_fields;

typedef struct { const char *cls, *name, *sig; jni_handler h; } handler_reg;
static handler_reg g_handlers[1024];
static int g_nhandlers;

void jni_register(const char *cls, const char *name, const char *sig, jni_handler h) {
    if (g_nhandlers < 1024) g_handlers[g_nhandlers++] = (handler_reg){ cls, name, sig, h };
}
static jni_handler find_handler(const char *cls, const char *name, const char *sig) {
    jni_handler best = NULL;
    int best_score = -1;
    for (int i = 0; i < g_nhandlers; i++) {
        handler_reg *r = &g_handlers[i];
        if (strcmp(r->name, name)) continue;
        bool cls_ok = !strcmp(r->cls, "*") || !strcmp(r->cls, cls);
        bool sig_ok = !strcmp(r->sig, "*") || !strcmp(r->sig, sig);
        if (!cls_ok || !sig_ok) continue;
        int score = (strcmp(r->cls, "*") ? 2 : 0) + (strcmp(r->sig, "*") ? 1 : 0);
        if (score > best_score) { best = r->h; best_score = score; }
    }
    return best;
}

// ---- objects ----
static jobj *new_obj(int kind, jclass_s *cls) {
    jobj *o = calloc(1, sizeof *o);
    o->magic = JOBJ_MAGIC;
    o->kind = kind;
    o->cls = cls;
    return o;
}
static bool is_obj(const void *p) { return p && ((const jobj *)p)->magic == JOBJ_MAGIC; }

jclass_s *jni_class(const char *name) {
    char n[192];
    // accept "Lpkg/Cls;" and "pkg.Cls"
    if (name[0] == 'L' && name[strlen(name) - 1] == ';') snprintf(n, sizeof n, "%.*s", (int)strlen(name) - 2, name + 1);
    else snprintf(n, sizeof n, "%s", name);
    for (char *p = n; *p; p++) if (*p == '.') *p = '/';
    AcquireSRWLockExclusive(&g_lock);
    jclass_s *c = g_classes;
    for (; c; c = c->next) if (!strcmp(c->name, n)) break;
    if (!c) {
        c = calloc(1, sizeof *c);
        c->obj.magic = JOBJ_MAGIC;
        c->obj.kind = K_CLASS;
        snprintf(c->name, sizeof c->name, "%s", n);
        snprintf(c->obj.tag, sizeof c->obj.tag, "class %s", n);
        c->next = g_classes;
        g_classes = c;
    }
    ReleaseSRWLockExclusive(&g_lock);
    return c;
}
jobj *jni_new_object(const char *class_name, const char *tag) {
    jobj *o = new_obj(K_INSTANCE, jni_class(class_name));
    snprintf(o->tag, sizeof o->tag, "%s", tag ? tag : class_name);
    return o;
}
jobj *jni_new_string(const char *s) {
    jobj *o = new_obj(K_STRING, jni_class("java/lang/String"));
    o->len = strlen(s ? s : "");
    o->str = malloc(o->len + 1);
    memcpy(o->str, s ? s : "", o->len + 1);
    snprintf(o->tag, sizeof o->tag, "\"%.40s\"", o->str);
    return o;
}
static int elem_size(char e) {
    switch (e) { case 'Z': case 'B': return 1; case 'C': case 'S': return 2; case 'I': case 'F': return 4; default: return 8; }
}
jobj *jni_new_array(char elem, int32_t n) {
    char cn[8] = { '[', elem, 0 };
    jobj *o = new_obj(K_ARRAY, jni_class(elem == 'L' ? "[Ljava/lang/Object;" : cn));
    o->elem = elem;
    o->n = n < 0 ? 0 : n;
    o->data = calloc(o->n ? o->n : 1, elem_size(elem));
    snprintf(o->tag, sizeof o->tag, "%c[%d]", elem, o->n);
    return o;
}
const char *jni_str(jobj *s) { return (is_obj(s) && s->kind == K_STRING) ? s->str : ""; }

static const char *describe(const void *p) {
    static _Thread_local char buf[4][96];
    static _Thread_local int k;
    char *b = buf[k++ & 3];
    if (!p) return "null";
    if (!is_obj(p)) { snprintf(b, 96, "%p(?)", p); return b; }
    snprintf(b, 96, "%s", ((const jobj *)p)->tag);
    return b;
}

// ---- signatures ----
static void parse_sig(jmeth *m) {
    const char *p = m->sig;
    m->nargs = 0;
    if (*p == '(') p++;
    while (*p && *p != ')') {
        char t = *p;
        while (*p == '[') { p++; t = 'L'; }
        if (*p == 'L') { p = strchr(p, ';'); t = 'L'; }
        if (m->nargs < 47) m->argt[m->nargs++] = t;
        if (p && *p) p++;
        if (!p) break;
    }
    m->argt[m->nargs] = 0;
    m->ret = (p && *p == ')') ? (p[1] == '[' ? 'L' : p[1]) : 'V';
}

static jmeth *get_method(jclass_s *c, const char *name, const char *sig, bool is_static) {
    AcquireSRWLockExclusive(&g_lock);
    jmeth *m = g_methods;
    for (; m; m = m->next)
        if (m->cls == c && m->is_static == is_static && !strcmp(m->name, name) && !strcmp(m->sig, sig)) break;
    bool fresh = !m;
    if (!m) {
        m = calloc(1, sizeof *m);
        m->cls = c;
        m->is_static = is_static;
        snprintf(m->name, sizeof m->name, "%s", name);
        snprintf(m->sig, sizeof m->sig, "%s", sig);
        parse_sig(m);
        m->h = find_handler(c->name, name, sig);
        m->next = g_methods;
        g_methods = m;
    }
    ReleaseSRWLockExclusive(&g_lock);
    if (fresh) log_msg(LOG_INFO, "jni", "%s %s.%s%s%s", is_static ? "GetStaticMethodID" : "GetMethodID", c->name, name, sig,
                       m->h ? "" : "   [no implementation]");
    return m;
}

static jfield *get_field(jclass_s *c, const char *name, const char *sig, bool is_static) {
    AcquireSRWLockExclusive(&g_lock);
    jfield *f = g_fields;
    for (; f; f = f->next)
        if (f->cls == c && f->is_static == is_static && !strcmp(f->name, name) && !strcmp(f->sig, sig)) break;
    bool fresh = !f;
    if (!f) {
        f = calloc(1, sizeof *f);
        f->cls = c; f->is_static = is_static;
        snprintf(f->name, sizeof f->name, "%s", name);
        snprintf(f->sig, sizeof f->sig, "%s", sig);
        f->next = g_fields;
        g_fields = f;
    }
    ReleaseSRWLockExclusive(&g_lock);
    if (fresh) log_msg(LOG_INFO, "jni", "%s %s.%s:%s", is_static ? "GetStaticFieldID" : "GetFieldID", c->name, name, sig);
    return f;
}
static jfield_val **field_list(jobj *o, jfield *f) {
    if (f->is_static) return &f->cls->statics;
    return &o->fields;
}
static jval field_get(jobj *o, jfield *f) {
    jval v = { 0 };
    if (!f || (!f->is_static && !is_obj(o))) return v;
    AcquireSRWLockShared(&g_lock);
    for (jfield_val *fv = *field_list(o, f); fv; fv = fv->next) if (fv->f == f) { v = fv->v; break; }
    ReleaseSRWLockShared(&g_lock);
    return v;
}
static void field_put(jobj *o, jfield *f, jval v) {
    if (!f || (!f->is_static && !is_obj(o))) return;
    AcquireSRWLockExclusive(&g_lock);
    jfield_val **l = field_list(o, f), *fv = *l;
    for (; fv; fv = fv->next) if (fv->f == f) break;
    if (!fv) { fv = calloc(1, sizeof *fv); fv->f = f; fv->next = *l; *l = fv; }
    fv->v = v;
    ReleaseSRWLockExclusive(&g_lock);
}
void jni_set_field(jobj *o, const char *name, const char *sig, jval v) {
    field_put(o, get_field(o->kind == K_CLASS ? (jclass_s *)o : o->cls, name, sig, o->kind == K_CLASS), v);
}

// ---- method invocation ----
static jval default_return(jmeth *m) {
    jval v = { 0 };
    if (m->ret == 'L' && strstr(m->sig, ")Ljava/lang/String;")) v.l = jni_new_string("");
    return v;
}

static jval dispatch(jobj *self, jmeth *m, const jval *args) {
    long n = InterlockedIncrement(&m->calls);
    if (m->h) {
        if (g_log_level >= LOG_DEBUG && n <= 3) log_msg(LOG_DEBUG, "jni", "call %s.%s%s", m->cls->name, m->name, m->sig);
        return m->h(m, self, args);
    }
    if (n <= 3) {
        char a[512] = "";
        size_t o = 0;
        for (int i = 0; i < m->nargs && o < sizeof a - 80; i++) {
            char t = m->argt[i];
            if (t == 'L') o += snprintf(a + o, sizeof a - o, "%s%s", i ? ", " : "", describe(args[i].l));
            else if (t == 'F') o += snprintf(a + o, sizeof a - o, "%s%g", i ? ", " : "", args[i].f);
            else if (t == 'D') o += snprintf(a + o, sizeof a - o, "%s%g", i ? ", " : "", args[i].d);
            else if (t == 'J') o += snprintf(a + o, sizeof a - o, "%s%lld", i ? ", " : "", (long long)args[i].j);
            else o += snprintf(a + o, sizeof a - o, "%s%d", i ? ", " : "", args[i].i);
        }
        log_msg(LOG_WARN, "jni", "unimplemented %s%s.%s(%s) %s -> default", m->is_static ? "static " : "", m->cls->name,
                m->name, a, m->sig);
    }
    return default_return(m);
}

static void args_from_va(jmeth *m, sysv_va *va, jval *out) {
    for (int i = 0; i < m->nargs; i++) {
        out[i].raw = 0;
        switch (m->argt[i]) {
        case 'F': out[i].f = (float)sysv_va_fp(va); break;   // floats are promoted to double in varargs
        case 'D': out[i].d = sysv_va_fp(va); break;
        case 'J': case 'L': out[i].raw = sysv_va_gp(va); break;
        default: out[i].i = (int32_t)sysv_va_gp(va); break;
        }
    }
}
static jval call_va(jobj *self, jmeth *m, sysv_va *va) {
    jval a[48];
    if (!m) { LOGE("JNI call with NULL jmethodID"); return (jval){ 0 }; }
    args_from_va(m, va, a);
    return dispatch(self, m, a);
}
static jval call_a(jobj *self, jmeth *m, const jval *args) {
    jval a[48] = { 0 };
    if (!m) { LOGE("JNI call with NULL jmethodID"); return (jval){ 0 }; }
    for (int i = 0; i < m->nargs; i++) a[i] = args[i];
    return dispatch(self, m, a);
}
jval jni_call_method(jobj *self, const char *name, const char *sig, const jval *args) {
    jclass_s *c = self->kind == K_CLASS ? (jclass_s *)self : self->cls;
    return call_a(self, get_method(c, name, sig, self->kind == K_CLASS), args);
}

// ---- JNIEnv functions ----
typedef void *E;   // JNIEnv*
#define F(name) static SYSV
F(GetVersion) int32_t jni_GetVersion(E e) { return 0x00010006; }
F(FindClass) jclass_s *jni_FindClass(E e, const char *name) {
    jclass_s *c = jni_class(name);
    LOGD("FindClass(%s)", name);
    return c;
}
F(GetSuperclass) jclass_s *jni_GetSuperclass(E e, jclass_s *c) {
    return (c && strcmp(c->name, "java/lang/Object")) ? jni_class("java/lang/Object") : NULL;
}
F(IsAssignableFrom) uint8_t jni_IsAssignableFrom(E e, jclass_s *a, jclass_s *b) { return 1; }
F(Throw) int32_t jni_Throw(E e, jobj *t) { LOGW("JNI Throw(%s)", describe(t)); return 0; }
F(ThrowNew) int32_t jni_ThrowNew(E e, jclass_s *c, const char *msg) { LOGW("JNI ThrowNew(%s, %s)", c ? c->name : "?", msg ? msg : ""); return 0; }
F(ExceptionOccurred) jobj *jni_ExceptionOccurred(E e) { return NULL; }
F(ExceptionDescribe) void jni_ExceptionDescribe(E e) {}
F(ExceptionClear) void jni_ExceptionClear(E e) {}
F(FatalError) void jni_FatalError(E e, const char *msg) { shim_abort(msg ? msg : "JNI FatalError"); }
F(PushLocalFrame) int32_t jni_PushLocalFrame(E e, int32_t n) { return 0; }
F(PopLocalFrame) jobj *jni_PopLocalFrame(E e, jobj *r) { return r; }
F(NewGlobalRef) jobj *jni_NewGlobalRef(E e, jobj *o) { return o; }
F(DeleteGlobalRef) void jni_DeleteGlobalRef(E e, jobj *o) {}
F(DeleteLocalRef) void jni_DeleteLocalRef(E e, jobj *o) {}
F(IsSameObject) uint8_t jni_IsSameObject(E e, jobj *a, jobj *b) { return a == b; }
F(NewLocalRef) jobj *jni_NewLocalRef(E e, jobj *o) { return o; }
F(EnsureLocalCapacity) int32_t jni_EnsureLocalCapacity(E e, int32_t n) { return 0; }
F(AllocObject) jobj *jni_AllocObject(E e, jclass_s *c) { return jni_new_object(c->name, NULL); }
SYSV jobj *jni_NewObjectV(E e, jclass_s *c, jmeth *ctor, sysv_va *va) {
    jobj *o = jni_new_object(c->name, NULL);
    if (ctor) call_va(o, ctor, va);
    LOGD("NewObject(%s) = %p", c->name, (void *)o);
    return o;
}
F(NewObjectA) jobj *jni_NewObjectA(E e, jclass_s *c, jmeth *ctor, const jval *a) {
    jobj *o = jni_new_object(c->name, NULL);
    if (ctor) call_a(o, ctor, a);
    return o;
}
F(GetObjectClass) jclass_s *jni_GetObjectClass(E e, jobj *o) {
    if (!is_obj(o)) { LOGW("GetObjectClass(%p): not an object", (void *)o); return jni_class("java/lang/Object"); }
    return o->kind == K_CLASS ? jni_class("java/lang/Class") : o->cls;
}
F(IsInstanceOf) uint8_t jni_IsInstanceOf(E e, jobj *o, jclass_s *c) { return o != NULL; }
F(GetMethodID) jmeth *jni_GetMethodID(E e, jclass_s *c, const char *n, const char *s) { return get_method(c, n, s, false); }
F(GetStaticMethodID) jmeth *jni_GetStaticMethodID(E e, jclass_s *c, const char *n, const char *s) { return get_method(c, n, s, true); }
F(GetFieldID) jfield *jni_GetFieldID(E e, jclass_s *c, const char *n, const char *s) { return get_field(c, n, s, false); }
F(GetStaticFieldID) jfield *jni_GetStaticFieldID(E e, jclass_s *c, const char *n, const char *s) { return get_field(c, n, s, true); }

// Call*Method families: V (SysV va_list), A (jvalue array). The variadic forms are asm thunks
// (asm_sysv.S) that build a va_list and jump to the V form.
#define CALLS(T, ctype, fld)                                                                                          \
    SYSV ctype jni_Call##T##MethodV(E e, jobj *o, jmeth *m, sysv_va *va) { return (ctype)call_va(o, m, va).fld; }      \
    SYSV ctype jni_Call##T##MethodA(E e, jobj *o, jmeth *m, const jval *a) { return (ctype)call_a(o, m, a).fld; }       \
    SYSV ctype jni_CallNonvirtual##T##MethodV(E e, jobj *o, jclass_s *c, jmeth *m, sysv_va *va) { return (ctype)call_va(o, m, va).fld; } \
    SYSV ctype jni_CallNonvirtual##T##MethodA(E e, jobj *o, jclass_s *c, jmeth *m, const jval *a) { return (ctype)call_a(o, m, a).fld; } \
    SYSV ctype jni_CallStatic##T##MethodV(E e, jclass_s *c, jmeth *m, sysv_va *va) { return (ctype)call_va((jobj *)c, m, va).fld; } \
    SYSV ctype jni_CallStatic##T##MethodA(E e, jclass_s *c, jmeth *m, const jval *a) { return (ctype)call_a((jobj *)c, m, a).fld; }
CALLS(Object, jobj *, l) CALLS(Boolean, uint8_t, z) CALLS(Byte, int8_t, b) CALLS(Char, uint16_t, c)
CALLS(Short, int16_t, s) CALLS(Int, int32_t, i) CALLS(Long, int64_t, j) CALLS(Float, float, f) CALLS(Double, double, d)
SYSV void jni_CallVoidMethodV(E e, jobj *o, jmeth *m, sysv_va *va) { call_va(o, m, va); }
SYSV void jni_CallVoidMethodA(E e, jobj *o, jmeth *m, const jval *a) { call_a(o, m, a); }
SYSV void jni_CallNonvirtualVoidMethodV(E e, jobj *o, jclass_s *c, jmeth *m, sysv_va *va) { call_va(o, m, va); }
SYSV void jni_CallNonvirtualVoidMethodA(E e, jobj *o, jclass_s *c, jmeth *m, const jval *a) { call_a(o, m, a); }
SYSV void jni_CallStaticVoidMethodV(E e, jclass_s *c, jmeth *m, sysv_va *va) { call_va((jobj *)c, m, va); }
SYSV void jni_CallStaticVoidMethodA(E e, jclass_s *c, jmeth *m, const jval *a) { call_a((jobj *)c, m, a); }

// Fields
#define FIELDS(T, ctype, fld)                                                                                      \
    static SYSV ctype jni_Get##T##Field(E e, jobj *o, jfield *f) { return (ctype)field_get(o, f).fld; }             \
    static SYSV void jni_Set##T##Field(E e, jobj *o, jfield *f, ctype v) { jval x = { 0 }; x.fld = v; field_put(o, f, x); } \
    static SYSV ctype jni_GetStatic##T##Field(E e, jclass_s *c, jfield *f) { return (ctype)field_get((jobj *)c, f).fld; } \
    static SYSV void jni_SetStatic##T##Field(E e, jclass_s *c, jfield *f, ctype v) { jval x = { 0 }; x.fld = v; field_put((jobj *)c, f, x); }
FIELDS(Object, jobj *, l) FIELDS(Boolean, uint8_t, z) FIELDS(Byte, int8_t, b) FIELDS(Char, uint16_t, c)
FIELDS(Short, int16_t, s) FIELDS(Int, int32_t, i) FIELDS(Long, int64_t, j) FIELDS(Float, float, f) FIELDS(Double, double, d)

// Strings (UTF-8 inside; UTF-16 on demand)
static size_t utf16_len(const char *s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    return n > 0 ? (size_t)n - 1 : 0;
}
F(NewString) jobj *jni_NewString(E e, const uint16_t *u, int32_t len) {
    char *s = malloc((size_t)len * 4 + 1);
    int n = WideCharToMultiByte(CP_UTF8, 0, (const wchar_t *)u, len, s, len * 4, NULL, NULL);
    s[n > 0 ? n : 0] = 0;
    jobj *o = jni_new_string(s);
    free(s);
    return o;
}
F(GetStringLength) int32_t jni_GetStringLength(E e, jobj *s) { return (int32_t)utf16_len(jni_str(s)); }
F(GetStringChars) const uint16_t *jni_GetStringChars(E e, jobj *s, uint8_t *copy) {
    const char *u = jni_str(s);
    size_t n = utf16_len(u);
    uint16_t *w = malloc((n + 1) * 2);
    MultiByteToWideChar(CP_UTF8, 0, u, -1, (wchar_t *)w, (int)n + 1);
    if (copy) *copy = 1;
    return w;
}
F(ReleaseStringChars) void jni_ReleaseStringChars(E e, jobj *s, const uint16_t *c) { free((void *)c); }
F(NewStringUTF) jobj *jni_NewStringUTF(E e, const char *s) { return s ? jni_new_string(s) : NULL; }
F(GetStringUTFLength) int32_t jni_GetStringUTFLength(E e, jobj *s) { return (int32_t)strlen(jni_str(s)); }
F(GetStringUTFChars) const char *jni_GetStringUTFChars(E e, jobj *s, uint8_t *copy) {
    if (copy) *copy = 0;
    if (!s) LOGW("GetStringUTFChars(null): returning \"\"");
    return jni_str(s);
}
F(ReleaseStringUTFChars) void jni_ReleaseStringUTFChars(E e, jobj *s, const char *c) {}
F(GetStringRegion) void jni_GetStringRegion(E e, jobj *s, int32_t start, int32_t len, uint16_t *buf) {
    const uint16_t *w = jni_GetStringChars(e, s, NULL);
    memcpy(buf, w + start, (size_t)len * 2);
    free((void *)w);
}
F(GetStringUTFRegion) void jni_GetStringUTFRegion(E e, jobj *s, int32_t start, int32_t len, char *buf) {
    const char *u = jni_str(s);   // approximation: indices treated as bytes (ASCII strings)
    memcpy(buf, u + start, (size_t)len);
    buf[len] = 0;
}

// Arrays
F(GetArrayLength) int32_t jni_GetArrayLength(E e, jobj *a) { return is_obj(a) ? a->n : 0; }
F(NewObjectArray) jobj *jni_NewObjectArray(E e, int32_t n, jclass_s *c, jobj *init) {
    jobj *a = jni_new_array('L', n);
    for (int32_t i = 0; i < n; i++) ((jobj **)a->data)[i] = init;
    return a;
}
F(GetObjectArrayElement) jobj *jni_GetObjectArrayElement(E e, jobj *a, int32_t i) {
    return (is_obj(a) && i >= 0 && i < a->n) ? ((jobj **)a->data)[i] : NULL;
}
F(SetObjectArrayElement) void jni_SetObjectArrayElement(E e, jobj *a, int32_t i, jobj *v) {
    if (is_obj(a) && i >= 0 && i < a->n) ((jobj **)a->data)[i] = v;
}
#define PARRAYS(T, code)                                                                                         \
    static SYSV jobj *jni_New##T##Array(E e, int32_t n) { return jni_new_array(code, n); }                        \
    static SYSV void *jni_Get##T##ArrayElements(E e, jobj *a, uint8_t *copy) { if (copy) *copy = 0; return is_obj(a) ? a->data : NULL; } \
    static SYSV void jni_Release##T##ArrayElements(E e, jobj *a, void *p, int32_t mode) {}                        \
    static SYSV void jni_Get##T##ArrayRegion(E e, jobj *a, int32_t s, int32_t n, void *buf) {                     \
        if (is_obj(a)) memcpy(buf, (char *)a->data + (size_t)s * elem_size(code), (size_t)n * elem_size(code)); }   \
    static SYSV void jni_Set##T##ArrayRegion(E e, jobj *a, int32_t s, int32_t n, const void *buf) {               \
        if (is_obj(a)) memcpy((char *)a->data + (size_t)s * elem_size(code), buf, (size_t)n * elem_size(code)); }
PARRAYS(Boolean, 'Z') PARRAYS(Byte, 'B') PARRAYS(Char, 'C') PARRAYS(Short, 'S') PARRAYS(Int, 'I') PARRAYS(Long, 'J')
PARRAYS(Float, 'F') PARRAYS(Double, 'D')
F(GetPrimitiveArrayCritical) void *jni_GetPrimitiveArrayCritical(E e, jobj *a, uint8_t *copy) { if (copy) *copy = 0; return is_obj(a) ? a->data : NULL; }
F(ReleasePrimitiveArrayCritical) void jni_ReleasePrimitiveArrayCritical(E e, jobj *a, void *p, int32_t mode) {}
F(GetStringCritical) const uint16_t *jni_GetStringCritical(E e, jobj *s, uint8_t *copy) { return jni_GetStringChars(e, s, copy); }
F(ReleaseStringCritical) void jni_ReleaseStringCritical(E e, jobj *s, const uint16_t *c) { free((void *)c); }

// Natives, monitors, VM, buffers
typedef struct { const char *name, *sig; void *fn; } JNINativeMethod;
F(RegisterNatives) int32_t jni_RegisterNatives(E e, jclass_s *c, const JNINativeMethod *m, int32_t n) {
    for (int32_t i = 0; i < n; i++) {
        jnative *nv = calloc(1, sizeof *nv);
        snprintf(nv->name, sizeof nv->name, "%s", m[i].name);
        snprintf(nv->sig, sizeof nv->sig, "%s", m[i].sig);
        nv->fn = m[i].fn;
        nv->next = c->natives;
        c->natives = nv;
        LOGI("RegisterNatives %s.%s%s -> %p", c->name, m[i].name, m[i].sig, m[i].fn);
    }
    return 0;
}
F(UnregisterNatives) int32_t jni_UnregisterNatives(E e, jclass_s *c) { return 0; }
F(MonitorEnter) int32_t jni_MonitorEnter(E e, jobj *o) { return 0; }
F(MonitorExit) int32_t jni_MonitorExit(E e, jobj *o) { return 0; }
F(GetJavaVM) int32_t jni_GetJavaVM(E e, void **vm) { *vm = g_java_vm; return 0; }
F(NewWeakGlobalRef) jobj *jni_NewWeakGlobalRef(E e, jobj *o) { return o; }
F(DeleteWeakGlobalRef) void jni_DeleteWeakGlobalRef(E e, jobj *o) {}
F(ExceptionCheck) uint8_t jni_ExceptionCheck(E e) { return 0; }
F(NewDirectByteBuffer) jobj *jni_NewDirectByteBuffer(E e, void *addr, int64_t cap) {
    jobj *o = new_obj(K_BUFFER, jni_class("java/nio/DirectByteBuffer"));
    o->buf = addr; o->cap = cap;
    snprintf(o->tag, sizeof o->tag, "ByteBuffer(%lld)", (long long)cap);
    return o;
}
F(GetDirectBufferAddress) void *jni_GetDirectBufferAddress(E e, jobj *o) { return is_obj(o) ? o->buf : NULL; }
F(GetDirectBufferCapacity) int64_t jni_GetDirectBufferCapacity(E e, jobj *o) { return is_obj(o) ? o->cap : -1; }
F(GetObjectRefType) int32_t jni_GetObjectRefType(E e, jobj *o) { return o ? 2 /* JNIGlobalRefType */ : 0; }

// Variadic entry points (asm_sysv.S)
#define VDECL(T) extern void jni_Call##T##Method(void), jni_CallNonvirtual##T##Method(void), jni_CallStatic##T##Method(void);
VDECL(Object) VDECL(Boolean) VDECL(Byte) VDECL(Char) VDECL(Short) VDECL(Int) VDECL(Long) VDECL(Float) VDECL(Double) VDECL(Void)
extern void jni_NewObject(void);

// ---- table assembly ----
static const char *const g_names[] = {
    "r0", "r1", "r2", "r3", "GetVersion", "DefineClass", "FindClass", "FromReflectedMethod", "FromReflectedField",
    "ToReflectedMethod", "GetSuperclass", "IsAssignableFrom", "ToReflectedField", "Throw", "ThrowNew",
    "ExceptionOccurred", "ExceptionDescribe", "ExceptionClear", "FatalError", "PushLocalFrame", "PopLocalFrame",
    "NewGlobalRef", "DeleteGlobalRef", "DeleteLocalRef", "IsSameObject", "NewLocalRef", "EnsureLocalCapacity",
    "AllocObject", "NewObject", "NewObjectV", "NewObjectA", "GetObjectClass", "IsInstanceOf", "GetMethodID",
#define CALLN(p) p "ObjectMethod", p "ObjectMethodV", p "ObjectMethodA", p "BooleanMethod", p "BooleanMethodV", p "BooleanMethodA", \
    p "ByteMethod", p "ByteMethodV", p "ByteMethodA", p "CharMethod", p "CharMethodV", p "CharMethodA", p "ShortMethod", p "ShortMethodV", \
    p "ShortMethodA", p "IntMethod", p "IntMethodV", p "IntMethodA", p "LongMethod", p "LongMethodV", p "LongMethodA", p "FloatMethod", \
    p "FloatMethodV", p "FloatMethodA", p "DoubleMethod", p "DoubleMethodV", p "DoubleMethodA", p "VoidMethod", p "VoidMethodV", p "VoidMethodA"
    CALLN("Call"), CALLN("CallNonvirtual"),
#define FLDN(p) p "ObjectField", p "BooleanField", p "ByteField", p "CharField", p "ShortField", p "IntField", p "LongField", p "FloatField", p "DoubleField"
    "GetFieldID", FLDN("Get"), FLDN("Set"), "GetStaticMethodID", CALLN("CallStatic"),
    "GetStaticFieldID", FLDN("GetStatic"), FLDN("SetStatic"),
    "NewString", "GetStringLength", "GetStringChars", "ReleaseStringChars", "NewStringUTF", "GetStringUTFLength",
    "GetStringUTFChars", "ReleaseStringUTFChars", "GetArrayLength", "NewObjectArray", "GetObjectArrayElement",
    "SetObjectArrayElement",
#define PAN(p, s) p "Boolean" s, p "Byte" s, p "Char" s, p "Short" s, p "Int" s, p "Long" s, p "Float" s, p "Double" s
    PAN("New", "Array"), PAN("Get", "ArrayElements"), PAN("Release", "ArrayElements"), PAN("Get", "ArrayRegion"),
    PAN("Set", "ArrayRegion"),
    "RegisterNatives", "UnregisterNatives", "MonitorEnter", "MonitorExit", "GetJavaVM", "GetStringRegion",
    "GetStringUTFRegion", "GetPrimitiveArrayCritical", "ReleasePrimitiveArrayCritical", "GetStringCritical",
    "ReleaseStringCritical", "NewWeakGlobalRef", "DeleteWeakGlobalRef", "ExceptionCheck", "NewDirectByteBuffer",
    "GetDirectBufferAddress", "GetDirectBufferCapacity", "GetObjectRefType", "GetModule",
};
#define NFUNCS (sizeof g_names / sizeof *g_names)
_Static_assert(NFUNCS == 234, "JNINativeInterface has 234 slots (incl. GetModule)");

#define I(n) { #n, (void *)jni_##n }
#define ICALL(p, T) I(p##T##Method), I(p##T##MethodV), I(p##T##MethodA)
#define ICALLS(T) ICALL(Call, T), ICALL(CallNonvirtual, T), ICALL(CallStatic, T)
#define IFLD(T) I(Get##T##Field), I(Set##T##Field), I(GetStatic##T##Field), I(SetStatic##T##Field)
#define IPA(T) I(New##T##Array), I(Get##T##ArrayElements), I(Release##T##ArrayElements), I(Get##T##ArrayRegion), I(Set##T##ArrayRegion)
static const struct { const char *name; void *fn; } g_impl[] = {
    I(GetVersion), I(FindClass), I(GetSuperclass), I(IsAssignableFrom), I(Throw), I(ThrowNew), I(ExceptionOccurred),
    I(ExceptionDescribe), I(ExceptionClear), I(FatalError), I(PushLocalFrame), I(PopLocalFrame), I(NewGlobalRef),
    I(DeleteGlobalRef), I(DeleteLocalRef), I(IsSameObject), I(NewLocalRef), I(EnsureLocalCapacity), I(AllocObject),
    I(NewObject), I(NewObjectV), I(NewObjectA), I(GetObjectClass), I(IsInstanceOf), I(GetMethodID),
    I(GetStaticMethodID), I(GetFieldID), I(GetStaticFieldID),
    ICALLS(Object), ICALLS(Boolean), ICALLS(Byte), ICALLS(Char), ICALLS(Short), ICALLS(Int), ICALLS(Long),
    ICALLS(Float), ICALLS(Double), ICALLS(Void),
    IFLD(Object), IFLD(Boolean), IFLD(Byte), IFLD(Char), IFLD(Short), IFLD(Int), IFLD(Long), IFLD(Float), IFLD(Double),
    I(NewString), I(GetStringLength), I(GetStringChars), I(ReleaseStringChars), I(NewStringUTF), I(GetStringUTFLength),
    I(GetStringUTFChars), I(ReleaseStringUTFChars), I(GetStringRegion), I(GetStringUTFRegion),
    I(GetArrayLength), I(NewObjectArray), I(GetObjectArrayElement), I(SetObjectArrayElement),
    IPA(Boolean), IPA(Byte), IPA(Char), IPA(Short), IPA(Int), IPA(Long), IPA(Float), IPA(Double),
    I(GetPrimitiveArrayCritical), I(ReleasePrimitiveArrayCritical), I(GetStringCritical), I(ReleaseStringCritical),
    I(RegisterNatives), I(UnregisterNatives), I(MonitorEnter), I(MonitorExit), I(GetJavaVM), I(NewWeakGlobalRef),
    I(DeleteWeakGlobalRef), I(ExceptionCheck), I(NewDirectByteBuffer), I(GetDirectBufferAddress),
    I(GetDirectBufferCapacity), I(GetObjectRefType),
};

static void *g_env_table[NFUNCS];
static void *g_env_obj = g_env_table;   // JNIEnv is a pointer to a pointer to the table
void *g_jni_env = &g_env_obj;

// JavaVM
static SYSV int32_t vm_DestroyJavaVM(void *vm) { return 0; }
static SYSV int32_t vm_AttachCurrentThread(void *vm, void **env, void *args) { *env = g_jni_env; return 0; }
static SYSV int32_t vm_DetachCurrentThread(void *vm) { return 0; }
static SYSV int32_t vm_GetEnv(void *vm, void **env, int32_t ver) { *env = g_jni_env; return 0; }
static void *g_vm_table[8] = { NULL, NULL, NULL, (void *)vm_DestroyJavaVM, (void *)vm_AttachCurrentThread,
                               (void *)vm_DetachCurrentThread, (void *)vm_GetEnv, (void *)vm_AttachCurrentThread };
static void *g_vm_obj = g_vm_table;
void *g_java_vm = &g_vm_obj;

void jni_init(void) {
    int implemented = 0;
    for (size_t i = 0; i < NFUNCS; i++) {
        void *fn = NULL;
        for (size_t k = 0; k < sizeof g_impl / sizeof *g_impl; k++)
            if (!strcmp(g_impl[k].name, g_names[i])) { fn = g_impl[k].fn; break; }
        if (fn) implemented++;
        else if (i >= 4) fn = stub_make_func("JNIEnv", g_names[i]);
        g_env_table[i] = fn;
    }
    LOGI("JNI: %d of %zu JNIEnv functions implemented, the rest log their calls", implemented, NFUNCS - 4);
}

void jni_report(void) {
    int n = 0;
    for (jmeth *m = g_methods; m; m = m->next) n++;
    LOGI("JNI: %d Java methods looked up by the engine:", n);
    for (jmeth *m = g_methods; m; m = m->next)
        LOGI("  %6ld x %s%s.%s%s%s", m->calls, m->is_static ? "static " : "", m->cls->name, m->name, m->sig, m->h ? "" : "  [unimplemented]");
}
