# Memo: where to spend the retention budget

**To:** VP Marketing · **Re:** retention campaign for the Olist customer base · **Data:** 98,198 orders, 94,983 customers, Sep 2016 to Aug 2018

## Recommendation

**Spend about R$94k on six segments (49.7k customers) and skip the other two (45k customers).**
Expected return: **1.88×** (R$176k of gross profit for R$94k). A blanket voucher to everyone would cost
R$137k for 1.66×: 46% more money for 10% more profit, and it is the first plan to lose money if response is
weaker than we assume.

| Segment | Customers | Avg basket | Budget | Expected ROI | Decision |
|---|---:|---:|---:|---:|---|
| New big spenders | 14,746 | R$304 | R$35.0k | 1.98× | **Target** |
| Lapsed big spenders | 14,314 | R$310 | R$27.3k | 1.83× | **Target** |
| Cooling down | 18,606 | R$159 | R$24.4k | 1.54× | **Target** |
| Champions (repeat, recent, high value) | 902 | R$177 | R$4.7k | 3.06× | **Target first** |
| Loyal (repeat) | 577 | R$122 | R$1.3k | 2.14× | **Target** |
| At-risk repeaters | 584 | R$154 | R$1.1k | 1.89× | **Target** |
| New customers (small basket) | 22,158 | R$80 | R$22.9k | 1.29× | Skip |
| Hibernating (small basket, old) | 23,096 | R$80 | R$20.6k | 1.09× | Skip |

## Why

1. **Almost nobody comes back by themselves.** 2.2% of customers ever bought twice; about 1% are expected to
   buy again in the next 6 months. "Churn" is the normal state, so a voucher wastes little on people who would
   have bought anyway. The waste in a blanket campaign is small baskets: the voucher and contact cost about
   the same per person, but a R$80 basket returns far less than a R$300 one.
2. **Value is concentrated.** The model's 12-month LTV puts 47% of future repeat revenue in the top 10% of
   customers. In the test period, customers with two purchase occasions were 4× as likely to buy again as
   one-time buyers, and those with three or more 22×. That is why the small repeat segments (Champions,
   Loyal) get the highest ROI per real spent.
3. **The models were checked on data they had not seen.** The purchase model predicted 821 repeat purchases in
   a 6-month holdout against 720 actual; the spend model predicted an average basket of R$149 against R$147.
   The churn model ranks customers 2× better than random in the top decile. That is modest, but enough to rank.

## Late deliveries: fix them for reviews, not as a retention play

7% of first orders arrive late. A late order costs **2 review stars** (4.3 → 2.2), which is large and certain.
Late customers also repurchase 21% less often (2.0% vs 1.6%), but after controlling for region, category,
basket and promised delivery time the difference is **not statistically significant**. Delivery reliability
protects ratings and seller reputation; it will not, on its own, bring customers back.

## Assumptions and how to de-risk them

No campaign data exists, so response (5% of would-be churners), margin (30%), voucher (10%) and contact cost
(R$0.50) are assumptions; the dashboard lets you change each one. The segment ranking is stable across the
sensitivity grid, but profit is not: at 30% margin, only Champions clear the bar at 2% response, and every
segment does at 10%.
**Next step:** run the campaign on a random half of each target segment for 8 weeks and keep the other half
as a control. The measured lift replaces the 5% guess, and the budget can then be scaled up or cut with evidence.
