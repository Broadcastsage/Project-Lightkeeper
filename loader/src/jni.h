// Fake Java environment: just enough of a JVM for the engine's JNI usage.
#pragma once
#include "common.h"

typedef union {
    uint8_t z; int8_t b; uint16_t c; int16_t s; int32_t i; int64_t j; float f; double d; void *l; uint64_t raw;
} jval;

enum { K_INSTANCE = 1, K_CLASS, K_STRING, K_ARRAY, K_BUFFER };
#define JOBJ_MAGIC 0x4A4F424Au

typedef struct jfield_val { struct jfield *f; jval v; struct jfield_val *next; } jfield_val;
typedef struct jclass_s jclass_s;

typedef struct jobj {
    uint32_t magic;
    int kind;
    jclass_s *cls;
    void *native;               // free slot for handlers (e.g. AssetManager state)
    char *str; size_t len;      // K_STRING: UTF-8
    char elem; int32_t n; void *data;   // K_ARRAY: element type Z B C S I J F D L
    void *buf; int64_t cap;     // K_BUFFER (direct ByteBuffer)
    jfield_val *fields;
    char tag[64];               // human-readable label for logs
} jobj;

typedef struct jnative { char name[96]; char sig[256]; void *fn; struct jnative *next; } jnative;

struct jclass_s {
    jobj obj;                   // a class is also an object
    char name[192];
    jclass_s *next;
    jfield_val *statics;
    jnative *natives;           // from RegisterNatives
};

typedef struct jmeth jmeth;
typedef jval (*jni_handler)(jmeth *m, jobj *self, const jval *args);

struct jmeth {
    jclass_s *cls;
    char name[96];
    char sig[320];
    bool is_static;
    jni_handler h;
    volatile long calls;
    char ret;                   // return type code (V Z B C S I J F D L)
    int nargs;
    char argt[48];
    jmeth *next;
};

typedef struct jfield { jclass_s *cls; char name[96]; char sig[192]; bool is_static; struct jfield *next; } jfield;

extern void *g_jni_env;   // JNIEnv*
extern void *g_java_vm;   // JavaVM*

void jni_init(void);
jclass_s *jni_class(const char *name);
jobj *jni_new_object(const char *class_name, const char *tag);
jobj *jni_new_string(const char *utf8);
jobj *jni_new_array(char elem, int32_t n);
const char *jni_str(jobj *s);   // "" for NULL
// Registers a Java method implementation. cls may be "*" (any class), sig may be "*" (any signature).
void jni_register(const char *cls, const char *name, const char *sig, jni_handler h);
void jni_set_field(jobj *o, const char *name, const char *sig, jval v);
jval jni_call_method(jobj *self, const char *name, const char *sig, const jval *args);
void jni_report(void);
