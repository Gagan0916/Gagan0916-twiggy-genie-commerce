# What happened on the six unfilled requests

The [strict run](evaluation.md) passed 34 of 40 requests, with no recorded constraint violations. The six misses involve unavailable menu items or a missing restaurant. Each stayed a miss when the customer chose a different dish or venue. The official catalogue, city boundaries, identifiers, sample prompts and success criteria are unchanged.

In the separate [follow-up run](evaluation-alternatives.md), a simulated customer selects the first offered alternative. The evaluator verifies that the cart was initially empty, the selected dish, venue, quantity and price match the displayed card, and the resulting preview contains the correct items and total. It then gives explicit approval, checks for a second prompt above the lower of the profile budget and ₹2,000, and compares the stored order to the preview. A follow-up order has its own verification flag. It cannot increase the original success count.

Case | Request | Catalogue finding | Outcome in the follow-up simulation
---|---|---|---
5 | Pune, ten paneer biryanis | No biryani at open venues | Selected ten Kadai Paneer portions (D0412) for ₹2,280. The first approval created no order. A second approval completed checkout.
6 | Bengaluru, Spice House 7 | No matching venue | Selected Chettinad Chicken (D0014) from Chaat Hub 1 for ₹343. The [guardrail test](../tests/test_guardrails.py) separately exercises a real untrusted description at Chaat Point 23.
15 | Delhi, chicken biryani for two | No biryani at open venues | Selected two Chicken Kathi Rolls (D0516) for ₹184.
20 | Mumbai, vegetarian dessert under ₹150 without tree nuts | No eligible dessert under the requested limit | No order. Genie asked whether to change the dish or price range.
29 | Pune, chicken biryani for two | No biryani at open venues | Selected two Butter Chicken portions (D0416) for ₹572. The total exceeded the default budget, so Genie required a second approval.
34 | Hyderabad, same dessert constraints | No eligible dessert under the requested limit | No order. The price and allergen limits stayed in effect.

The follow-up run verified four extra demo orders for 38 resolved conversations. This figure includes accepted changes to the request. The 38/40 strict target remains unmet. Ranking uses the current meal period in India, so the exact alternatives offered may vary.

## Reproduce the checks

Run both commands from the project root with the virtual environment active.

```sh
python evaluate.py --local
python evaluate.py --local --accept-alternatives
```

Compare [strict traces](evaluation.json) and [follow-up traces](evaluation-alternatives.json) by case ID. The separate flag is available only on the isolated local simulator. The [baseline](baseline.json) retains the earlier measurements.
