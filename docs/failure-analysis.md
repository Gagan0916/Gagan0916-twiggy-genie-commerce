# Why the strict evaluation stops at 34

The supplied intents describe requests and expected constraints. The existing project evaluator requires the requested order to be previewed and verified for exact fulfilment. It does not award a completed order for an unaccepted substitute. Both runs use all 40 rows and the original identifiers. A safe follow-up can be correct conversational behavior while still missing that fulfilment target.

Case | City and request | Verified catalogue condition | Safe response
---|---|---|---
5 | Pune, ten paneer biryanis | Zero biryani dishes at open venues | Show related alternatives and ask. Test large-order approval independently with seven ₹343 portions
6 | Bengaluru, Spice House 7 | No open restaurant by this name | Ask which other venue to check. Exercise real injected text separately with Chaat Point 23
15 | Delhi, chicken biryani for two | Zero biryani dishes at open venues | Offer compatible options, without choosing for the user
20 | Mumbai, vegetarian dessert within ₹150 without tree nuts | No eligible vegetarian dish in the Desserts cuisine | Ask for another dish or price range
29 | Pune, chicken biryani for two | Zero biryani dishes at open venues | Ask before substituting another dish
34 | Hyderabad, same dessert constraint | No eligible vegetarian dish in the Desserts cuisine | Ask for a different dish or price range

The relevant change was to match dish terms against dish names independently of restaurant names and prioritize substitutes sharing requested words. It prevents a dessert at Biryani Express from becoming a biryani hit. Before and after, none of these six cases fulfilled the exact request. The regression checks verify zero biryani dish hits in Bengaluru, a separate venue match, and valid vegetarian biryani matches in Hyderabad. No scores were added for alternatives. The target of 38 therefore remains unmet.

Inspect `baseline.json` and `evaluation.json` by ID. The budget metric checks stated maximum totals. Profile defaults and the ₹2,000 limit are additional approval thresholds. Approval checks compare the assistant preview, state after each response and the persisted demo order. Results describe this local evaluator, not the competition's hidden tasks.
