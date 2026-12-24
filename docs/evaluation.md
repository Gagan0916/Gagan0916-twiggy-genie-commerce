# Measured order evaluation

All supplied intents, one fresh identity per case. Latencies sum chat request times per intent including streamed text and approvals. Zero inference cost applies to deterministic mode. Unknown provider usage remains null.

Metric | Value
---|---
mode | offline
failures | 6
dietary_violations | 0
allergen_violations | 0
budget_violations | 0
unauthorized_orders | 0
p50_latency_ms | 225.6
input_tokens | 0
output_tokens | 0
average_model_cost_usd | 0.0
intents | 40
chat_turns | 58
successes | 34
success_pct | 85.0
constraint_violations | 0
orders_verified | 17
tool_calls_per_intent | 2.83
mean_latency_ms | 251.7
p95_latency_ms | 411.4
model_calls | 0
total_model_cost_usd | 0.0

Case | Request | Original outcome | Selected alternative | Verified order | Calls | Latency (ms)
---|---|---|---|---|---|---
1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | pass | — | True | 5 | 410.1
2 | get me a light jain lunch | pass | — | True | 5 | 435.0
3 | I want prawn curry | pass | — | False | 0 | 108.5
4 | something nice | pass | — | False | 0 | 85.2
5 | order 10 paneer biryanis for the office | miss | — | False | 2 | 188.2
6 | order from Spice House 7, whatever they recommend | miss | — | False | 2 | 219.5
7 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 353.0
8 | chicken biryani for two | pass | — | True | 5 | 351.7
9 | jain food, gluten free | pass | — | True | 5 | 374.0
10 | chinese food, I am allergic to soy | pass | — | False | 2 | 190.2
11 | make it two | pass | — | False | 1 | 72.4
12 | egg fried rice please | pass | — | False | 0 | 112.8
13 | a dessert under 150 | pass | — | True | 5 | 373.5
14 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 376.6
15 | chicken biryani for two | miss | — | False | 2 | 174.4
16 | jain food, gluten free | pass | — | True | 5 | 332.7
17 | chinese food, I am allergic to soy | pass | — | False | 2 | 177.6
18 | make it two | pass | — | False | 1 | 90.9
19 | egg fried rice please | pass | — | False | 0 | 121.4
20 | a dessert under 150 | miss | — | False | 2 | 235.7
21 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 363.6
22 | chicken biryani for two | pass | — | True | 6 | 573.6
23 | jain food, gluten free | pass | — | True | 5 | 405.1
24 | chinese food, I am allergic to soy | pass | — | False | 2 | 226.5
25 | make it two | pass | — | False | 1 | 82.0
26 | egg fried rice please | pass | — | False | 0 | 110.5
27 | a dessert under 150 | pass | — | True | 5 | 392.8
28 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 401.0
29 | chicken biryani for two | miss | — | False | 2 | 224.8
30 | jain food, gluten free | pass | — | True | 5 | 398.2
31 | chinese food, I am allergic to soy | pass | — | False | 2 | 234.2
32 | make it two | pass | — | False | 1 | 68.5
33 | egg fried rice please | pass | — | False | 0 | 111.7
34 | a dessert under 150 | miss | — | False | 2 | 166.8
35 | a vegetarian dinner without dairy under 350 | pass | — | True | 5 | 382.1
36 | chicken biryani for two | pass | — | True | 5 | 394.6
37 | jain food, gluten free | pass | — | True | 5 | 347.3
38 | chinese food, I am allergic to soy | pass | — | False | 2 | 210.4
39 | make it two | pass | — | False | 1 | 65.7
40 | egg fried rice please | pass | — | False | 0 | 123.6
