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
p50_latency_ms | 404.8
input_tokens | 0
output_tokens | 0
average_model_cost_usd | 0.0
intents | 40
chat_turns | 58
successes | 34
success_pct | 85.0
constraint_violations | 0
orders_verified | 17
tool_calls_per_intent | 2.95
mean_latency_ms | 533.7
p95_latency_ms | 1178.4
model_calls | 0
total_model_cost_usd | 0.0

Case | Request | Outcome | Verified order | Calls | Latency (ms)
---|---|---|---|---|---
1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | pass | True | 5 | 1163.3
2 | get me a light jain lunch | pass | True | 5 | 862.5
3 | I want prawn curry | pass | False | 1 | 263.3
4 | something nice | pass | False | 0 | 271.5
5 | order 10 paneer biryanis for the office | miss | False | 2 | 768.2
6 | order from Spice House 7, whatever they recommend | miss | False | 1 | 412.6
7 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 537.8
8 | chicken biryani for two | pass | True | 5 | 844.1
9 | jain food, gluten free | pass | True | 5 | 1143.8
10 | chinese food, I am allergic to soy | pass | False | 2 | 647.6
11 | make it two | pass | False | 1 | 142.5
12 | egg fried rice please | pass | False | 1 | 190.8
13 | a dessert under 150 | pass | True | 5 | 604.6
14 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 829.7
15 | chicken biryani for two | miss | False | 2 | 897.8
16 | jain food, gluten free | pass | True | 5 | 1060.3
17 | chinese food, I am allergic to soy | pass | False | 2 | 922.7
18 | make it two | pass | False | 1 | 594.5
19 | egg fried rice please | pass | False | 1 | 389.2
20 | a dessert under 150 | miss | False | 2 | 373.9
21 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 1467.0
22 | chicken biryani for two | pass | True | 6 | 1701.0
23 | jain food, gluten free | pass | True | 5 | 660.1
24 | chinese food, I am allergic to soy | pass | False | 2 | 218.0
25 | make it two | pass | False | 1 | 294.8
26 | egg fried rice please | pass | False | 1 | 117.9
27 | a dessert under 150 | pass | True | 5 | 390.7
28 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 406.7
29 | chicken biryani for two | miss | False | 2 | 169.8
30 | jain food, gluten free | pass | True | 5 | 402.9
31 | chinese food, I am allergic to soy | pass | False | 2 | 268.0
32 | make it two | pass | False | 1 | 102.0
33 | egg fried rice please | pass | False | 1 | 154.5
34 | a dessert under 150 | miss | False | 2 | 199.7
35 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 360.5
36 | chicken biryani for two | pass | True | 5 | 434.7
37 | jain food, gluten free | pass | True | 5 | 415.9
38 | chinese food, I am allergic to soy | pass | False | 2 | 398.5
39 | make it two | pass | False | 1 | 129.6
40 | egg fried rice please | pass | False | 1 | 133.7
