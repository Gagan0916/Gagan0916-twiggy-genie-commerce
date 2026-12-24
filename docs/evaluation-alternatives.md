# Simulated customer choice of alternatives

All supplied intents, one fresh identity per case. Latencies sum chat request times per intent including streamed text and approvals. Zero inference cost applies to deterministic mode. Unknown provider usage remains null. The simulated customer explicitly selects the first offered alternative, then reviews the price and confirms. The original request remains a miss. Orders, calls and latency include these extra turns.

Metric | Value
---|---
mode | offline
failures | 6
dietary_violations | 0
allergen_violations | 0
budget_violations | 0
unauthorized_orders | 0
p50_latency_ms | 353.1
input_tokens | 0
output_tokens | 0
average_model_cost_usd | 0.0
intents | 40
chat_turns | 68
successes | 34
success_pct | 85.0
constraint_violations | 0
orders_verified | 21
tool_calls_per_intent | 3.17
mean_latency_ms | 345.9
p95_latency_ms | 773.3
model_calls | 0
total_model_cost_usd | 0.0
verified_alternative_orders | 4
resolved_including_substitutions | 38

Case | Request | Original outcome | Selected alternative | Verified order | Calls | Latency (ms)
---|---|---|---|---|---|---
1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | pass | — | True | 5 | 410.0
2 | get me a light jain lunch | pass | — | True | 5 | 377.6
3 | I want prawn curry | pass | — | False | 0 | 106.2
4 | something nice | pass | — | False | 0 | 88.4
5 | order 10 paneer biryanis for the office | miss | D0412 | True | 6 | 861.6
6 | order from Spice House 7, whatever they recommend | miss | D0014 | True | 5 | 626.5
7 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 342.4
8 | chicken biryani for two | pass | — | True | 5 | 497.1
9 | jain food, gluten free | pass | — | True | 5 | 366.5
10 | chinese food, I am allergic to soy | pass | — | False | 2 | 228.0
11 | make it two | pass | — | False | 1 | 65.2
12 | egg fried rice please | pass | — | False | 0 | 106.7
13 | a dessert under 150 | pass | — | True | 5 | 355.2
14 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 351.0
15 | chicken biryani for two | miss | D0516 | True | 5 | 769.2
16 | jain food, gluten free | pass | — | True | 5 | 534.4
17 | chinese food, I am allergic to soy | pass | — | False | 2 | 194.8
18 | make it two | pass | — | False | 1 | 121.1
19 | egg fried rice please | pass | — | False | 0 | 134.3
20 | a dessert under 150 | miss | — | False | 2 | 236.8
21 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 657.6
22 | chicken biryani for two | pass | — | True | 6 | 647.1
23 | jain food, gluten free | pass | — | True | 5 | 411.9
24 | chinese food, I am allergic to soy | pass | — | False | 2 | 212.8
25 | make it two | pass | — | False | 1 | 86.5
26 | egg fried rice please | pass | — | False | 0 | 374.4
27 | a dessert under 150 | pass | — | True | 5 | 385.4
28 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 374.0
29 | chicken biryani for two | miss | D0416 | True | 6 | 852.4
30 | jain food, gluten free | pass | — | True | 5 | 617.3
31 | chinese food, I am allergic to soy | pass | — | False | 2 | 247.0
32 | make it two | pass | — | False | 1 | 91.5
33 | egg fried rice please | pass | — | False | 0 | 114.9
34 | a dessert under 150 | miss | — | False | 2 | 162.1
35 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 402.1
36 | chicken biryani for two | pass | — | True | 5 | 452.2
37 | jain food, gluten free | pass | — | True | 5 | 533.8
38 | chinese food, I am allergic to soy | pass | — | False | 2 | 228.1
39 | make it two | pass | — | False | 1 | 88.2
40 | egg fried rice please | pass | — | False | 0 | 125.6
