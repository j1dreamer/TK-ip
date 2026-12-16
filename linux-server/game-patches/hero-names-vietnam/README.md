# Vietnamese hero-name fix for iOS v14

The live 2.4.52 resource patch replaces `/config/job.xml` with Chinese names. The v14 IPA font contains Vietnamese and Latin glyphs but not CJK glyphs, so the game renders those names as `???`.

`cn.2.4.63.rvp` is a 5,043-byte follow-up resource patch. It preserves the 2.4.52 job data and replaces its 102 name fields with the corresponding names from the IPA's base `/config/job.xml`. This uses the IPA's existing proper-name spellings (Garen, Ashe, and so on), so the client does not need to be rebuilt.

Append [`patch-entry.xml`](patch-entry.xml) to the server's existing `/patch/patch.xml` manifest. Put `cn.2.4.63.rvp` in the same patch-file store that currently serves `cn.2.4.52.rvp` through `/patch/patch.xml?file=...`. Keep the existing patch entries. Restart the game after the resource downloads.

The current IPA is a compiled binary. The `ios-port/ios-app` source in this workspace is a Metal character-rendering prototype, not the playable client or its engine. The Dynamic Island inset therefore cannot be applied to the playable IPA from the available source; it requires the real iOS engine/UI source so the rendered viewport and touch coordinates can be adjusted together.
