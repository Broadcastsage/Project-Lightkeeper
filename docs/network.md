# Destiny Rising: network analysis (static)

Date: 2026-12-21. Client 1.3.61482375 (`com.netease.g108na`), x86_64 libraries from the APK.

## Engine and client
- Engine: **NetEase Messiah** (more than 20,000 `Messiah` references in `libGame.so`).
- Game logic in **Python** (several versions are referenced; 3.12 is the most frequent). Look for the script packages inside `data/.../files/Package` and `Engine`.
- `libunisec.so`: NetEase's protection/anti-tamper layer. Do not touch it while the servers are live.

## Game protocol (the critical piece for the server emulator)
- Transport: **KCP over UDP** (`async_kcp_connection_impl`, `kcp_listen_connection`; `libCommonLib.so` has its own variant `ICCKCP_*`).
- RPC: **protobuf** with services in the `mobile.server` namespace:
  - `IGateService` (client → server) and `IGateClient` (server → client), with two implementations: `mb_gate_client` and `sr_gate_client`.
  - Visible messages: `Ping`, `TraceRoute`, `GateMsg`, `CtrlMsg`, `UserData`, `GameLoad`, `SpaceData`, `AreaCreateEntityMsg`, `AoiInfo`/`AoiProp`/`AoiGuid`, `PropDict`/`PropItem`/`PropValue`, `Position`, `Direction`, `GroupInfo`, `EncryptString`…
  - This is the classic NetEase entity/AOI model: the server pushes entities and properties, and the client sends RPCs to entities.
- Encryption: OpenSSL 1.1.1k (libGame) / 1.1.1q (libCommonLib). There is an `EncryptString` type and "encrypted module" in Python. The KCP channel probably negotiates a session key; this needs confirming with a capture.
- No certificate-pinning strings found (the "pinning" matches were animation names). Not conclusive: it may be implemented without descriptive strings.

## Domains found in local data (SDK and services, not the game gate)
- Login/SDK: `protocol.unisdk.easebar.com`, `sdk-os.mpsdk.easebar.com`, `g108naxx2gb.gmsdk.gameyw.easebar.com`, `unisdk.update.netease.com`
- Announcements/notices: `g108na-announcement.h5.easebar.com`, `notice.easebar.com`
- Telemetry/network: `explore.pharos.easebar.com`, `data-detect.nie.easebar.com`, `audiostatlog.cc.easebar.com`
- Others: `kefu` (support), `cashier.matrix` (payments), `inneraudioms.cc` (voice chat), `sdkgate.pushv3.easebar.com:25004` (push), Discord.
- The gate address (IP:UDP port) does **not** appear statically: it is probably fetched at runtime (server list over HTTPS).

## Next step
Observe live connections with the game open (root, `/proc/net/udp*` filtered by UID 10050), with no client changes, to get the gate IP/port and the HTTPS hosts used to log in.
