# Six-minute judge demonstration

Prepare the development build, a second isolated browser, Inspector and the [completed results](docs/evaluation.md). Keep tokens off screen. Use a fresh Bengaluru account and fictional address. Delivery and payment are simulated. Allow for the one-minute status change while showing other features.

Time | Show | What to do and what to watch
---|---|---
0:00–0:20 | 1. Store | Browse nearby restaurants and sort by distance. Search “biryani” in Bengaluru. Point to the separate Biryani Express venue and the empty dish list. Clear the query.
0:20–0:55 | 2. Account | Select Sign in or the account icon, create an account, then save Example Road in Bengaluru, veg, peanut and a ₹1,000 default. The last saved address becomes the default.
0:55–1:20 | 3. Discovery | Ask Genie “Find spicy vegetarian food under ₹300 that arrives within 30 minutes. No peanuts.” Expand the tool activity and compare the three eligible cards.
1:20–1:55 | 4. Edit | Say “Add the second one”, then “Make it two”. If the pair exceeds ₹300, show the refusal and unchanged total. Say “Clear cart”, then “Order Mysore Masala Dosa”, then “Make it two”. This separate request has room under the profile budget.
1:55–2:10 | 5. Allergy | Ask for “Prawn curry” only if demonstrating a shellfish profile. For this peanut account, open the Inspector session below and attempt D0010. Show that the cart remains empty. Return to the site's two portions.
2:10–2:30 | 6. Preview | Say “Place my order”. Point out the restaurant, quantities, final rupees, zero fees, ETA, address and explicit question. Show that order history is empty.
2:30–2:45 | 7. Approval | Click “Yes, confirm” once. Show the new order ID. No money or dispatch is involved.
2:45–3:15 | 8. Tracking | Check Orders for the timeline, return to Genie and keep the tab open for the next transition. Reload to show durable history.
3:15–4:00 | 9. MCP | Use [Inspector](docs/MCP_SETUP.md) with the separate ₹500 session. Show the schema, D0001, the cart and preview. Demonstrate that an invalid ID cannot place it. The original browser should now show “Order accepted”.
4:00–4:30 | 10. Evaluation | Open the 40-case report. Explain the six unfilled requests, the number of persisted orders and the zero observed violations. Show the independent concurrent-submit test.
4:30–5:00 | 11. Voice | In a supported secure browser, tap the mic and say “Mujhe ₹250 ke andar spicy veg food chahiye.” Review the editable transcript and send. Turn audio on or use typed input if microphone access is unavailable. Pause the preview with “No”.
5:00–6:00 | 12. Group | Clear the cart. Create a group at Chaat Hub 1. Open the invite in an isolated browser. Add an alias and one eligible dish, change its quantity, then show both subtotals, the host total and host-only review. Return to Orders for the simulated delivery updates.

For a high-value demonstration, preview seven D0001 portions on an empty basket. The server total is ₹2,401. Approve once, repeat “yes” to show that no order exists, then use “confirm total” if you want a simulated order.

## Ten engineering questions

1. **Why enforce the ID in code?** A generated sentence cannot prove consent. A server-issued ID ties one short-lived preview to an authenticated owner, prices, address and cart version. The client must still ask the human.
2. **When does Genie ask a question?** It resolves recent selections and quantities against the saved shortlist or cart. An absent target, multiple plausible lines, or an underspecified meal prompts one question. It never guesses which pending order to approve.
3. **What changed after an evaluation failure?** Case 5 asks for paneer biryani in Pune. There is no biryani there. Dish matching now excludes restaurant-name matches and suggestions prioritize shared food words. The strict result is 34/40. In the [separate follow-up simulation](docs/evaluation-alternatives.md), the customer chose ten Kadai Paneer portions for ₹2,280 and confirmed twice. Including this and three other substitutions, 38 conversations reached a resolution.
4. **How are hostile descriptions handled?** The original fixture remains intact. Runtime catalogue rows omit descriptions. The planner only receives an utterance and search schema. The backend retains ownership, policy and approval decisions.
5. **How are users isolated?** An expiring bearer digest resolves to a server-side owner. Order and cart lookups use that owner's state. A group link allows only narrowly scoped participation.
6. **How are duplicates prevented?** One writer locks the owner row, revalidates the active preview, consumes its digest and persists the order in the same transaction. Six simultaneous approvals produced one order on both tested databases.
7. **How is ETA calculated?** Haversine distance times three minutes per kilometre, rounded up, plus the slowest dish's prep time. The accelerated four-minute demonstration is a separate clock.
8. **How do external clients authenticate?** Obtain a fresh bearer with the four-field evaluator request. Use it on Streamable HTTP initialize, tools/list and tools/call.
9. **What happens on provider failure?** The bounded search planner falls back to local parsing and the UI indicates offline mode. No model can manufacture an approval. Report missing token or price data as unknown.
10. **What would scaling require?** Split large order histories out of owner aggregates, paginate search and history, cap shared pool sizes, distribute rate limits and per-owner conversation coordination, index hot queries, move event fan-out to a shared broker and test load and recovery with production-like traffic.
