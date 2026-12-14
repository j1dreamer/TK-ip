# DEX invoke inventory: Soha / game integration

Input: `lol truyền kỳ update_btd.apk` (local static read only). Tool: `dex_invokes.py`.

## Inventory

| DEX | Classes | Recorded invoke sites |
|---|---:|---:|
| classes.dex | 2,040 | 43,416 |
| classes2.dex | 1 | 14 |
| classes3.dex | 2 | 331 |
| **Total** | **2,043** | **43,761** |

## Call chain follow-up

Verified direct call sites: `MooreService.<init>(Activity)` -> `DBLTask.<init>(Context,String)`; `MooreService.onExecute()` -> `DBLTask.callTask(CustomEvent)`; `MooreService.inCancel()` -> `DBLTask.getInstance(Context)` and `DBLTask.cancelTask()`; `DBLTask$DBLAsyncTaskTask.doInBackground(...)` -> `PushSoHa.pushToDBL(String)`. This establishes the helper chain, but the inventory did not establish which game method calls `MooreService`. No direct caller outside the `com/cdzx/tthero/gp/soha` namespace to `BotJsonActivity`/`BotJsonLaunch` was found. `BotJsonLaunch.run()` calls `Activity.startActivity(Intent)`, which alone does not prove the game launches it or that it is a login flow. No native-to-Java login bridge or complete login path is established by these call sites.

Offsets in `dex-invokes.json` are byte offsets from the start of the method instruction array.

Machine-readable call-site evidence is in `dex-invokes.json`. Each row gives DEX, caller/callee descriptors, byte offset from the start of the method's instruction array, and invoke opcode.

## Direct calls into Soha-named classes

These are the unique direct call-site pairs where the caller is outside the `soha` package and the target contains `soha`:

* `classes.dex`: `com/moore/sh/custom/DBLTask$DBLAsyncTaskTask.doInBackground([Ljava/lang/Void;)Ljava/lang/Boolean;` calls `com/moore/sh/custom/DBLTask.access$0(...)` and `com/moore/sh/custom/PushSoHa.pushToDBL(Ljava/lang/String;)I`.
* `classes.dex`: constructors `com/moore/sh/custom/DBLTask.<init>(Context)` and `<init>(Context,String)` each call `com/moore/sh/custom/PushSoHa.<init>(Context)`.

In `classes3.dex`, classes use the `com/cdzx/tthero/gp/soha/` namespace (including `BotJsonActivity` and `BotJsonLaunch`). `BotJsonLaunch.run()` calls `Activity.startActivity(Intent)`. `BotJsonActivity` has activity lifecycle/result handlers and methods including `onClick`, `read`, `valid`, and `message`; these are internal class calls, and the package name alone does not prove an authentication flow.

## Limits

This is static invoke-site extraction, not control-flow analysis: it cannot prove which calls execute or the runtime login sequence. It records standard `invoke-*` method-index calls (35c/3rc); invoke-polymorphic/custom targets are not resolved into method names. Payloads and instruction widths are handled for ordinary DEX opcodes, but optimized/unknown opcodes and malformed DEX can still misalign scanning. Thus treat totals and findings as a practical inventory, not a completeness guarantee. The APK was neither run nor contacted over the network.
