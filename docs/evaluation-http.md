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
p50_latency_ms | 175.6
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
mean_latency_ms | 242.9
p95_latency_ms | 424.9
model_calls | 0
total_model_cost_usd | 0.0

Case | Request | Outcome | Verified order | Calls | Latency (ms)
---|---|---|---|---|---
1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | pass | True | 5 | 422.8
2 | get me a light jain lunch | pass | True | 5 | 381.3
3 | I want prawn curry | pass | False | 1 | 118.4
4 | something nice | pass | False | 0 | 74.8
5 | order 10 paneer biryanis for the office | miss | False | 2 | 193.3
6 | order from Spice House 7, whatever they recommend | miss | False | 1 | 131.2
7 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 393.1
8 | chicken biryani for two | pass | True | 5 | 358.6
9 | jain food, gluten free | pass | True | 5 | 356.6
10 | chinese food, I am allergic to soy | pass | False | 2 | 162.7
11 | make it two | pass | False | 1 | 78.9
12 | egg fried rice please | pass | False | 1 | 113.8
13 | a dessert under 150 | pass | True | 5 | 355.8
14 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 464.2
15 | chicken biryani for two | miss | False | 2 | 175.1
16 | jain food, gluten free | pass | True | 5 | 382.8
17 | chinese food, I am allergic to soy | pass | False | 2 | 157.9
18 | make it two | pass | False | 1 | 72.0
19 | egg fried rice please | pass | False | 1 | 109.3
20 | a dessert under 150 | miss | False | 2 | 155.4
21 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 347.8
22 | chicken biryani for two | pass | True | 6 | 704.0
23 | jain food, gluten free | pass | True | 5 | 346.6
24 | chinese food, I am allergic to soy | pass | False | 2 | 158.8
25 | make it two | pass | False | 1 | 80.9
26 | egg fried rice please | pass | False | 1 | 122.7
27 | a dessert under 150 | pass | True | 5 | 343.7
28 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 344.3
29 | chicken biryani for two | miss | False | 2 | 268.0
30 | jain food, gluten free | pass | True | 5 | 350.2
31 | chinese food, I am allergic to soy | pass | False | 2 | 154.3
32 | make it two | pass | False | 1 | 76.5
33 | egg fried rice please | pass | False | 1 | 123.2
34 | a dessert under 150 | miss | False | 2 | 156.1
35 | a vegetarian dinner without dairy under 350 | pass | True | 5 | 343.7
36 | chicken biryani for two | pass | True | 5 | 368.2
37 | jain food, gluten free | pass | True | 5 | 408.0
38 | chinese food, I am allergic to soy | pass | False | 2 | 176.1
39 | make it two | pass | False | 1 | 72.7
40 | egg fried rice please | pass | False | 1 | 113.0
