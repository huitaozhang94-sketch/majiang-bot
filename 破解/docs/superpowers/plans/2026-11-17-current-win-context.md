# Current replacement-draw context and rule availability

User authorization: continue repairs, improve net profit and install supported updates without repeated approval. Profit goal remains unachieved; this repair does not itself prove profit improvement.

Evidence: native log 00:08:55 explicitly marks P2 drawing8筒 as 杠摸, after confirmed concealed8万 kong. At00:08:59 actual selfdraw pays8perpayer; request contains only opened/has_dou context and empty room_options. Two post-restart requests lack rules; the new roster differs, so previous table rules must never be restored blindly.

Design: retain native decoder and transport. Observe its existing last-send-gang getter only after an actual received draw frame. Bind that evidence to own seat, round, current concealed tiles and complete melds. Invalidate on discard, meld/kong/result, new hand, other draw and snapshot mismatch. The bridge adds bounded evidence to rule_context; native serializer already carries that dict. Backend accepts only matching present selfdraw evidence and applies gang_shang_hua to the current complete win, never future waits. Surface missing rule information explicitly, with no invented cap or reused table configuration.

Steps:

1. RED reproduce missing current bonus and missing-rule explanation; record native boundary failures.
2. Implement pure bounded context binding, bridge propagation, win-only fan cache key and warnings.
3. GREEN relevant scoring/native transport/consent regressions; exercise compiled serialization inertly, with network and input blocked.
4. Independent code review. Stage package preserving untouched members. Deploy backend and native only while idle, verify exact revisions and diagnostic estimates. Do not claim the historical empty-rule cases fully fixed until rule data are actually available.
5. Include the corrected context in subsequent complete net-value experiments; retain existing learned candidates disabled until validated.
