# BizMind 2-Year Synthetic Training Dataset Dictionary

- **Historical coverage**: 730 days (`2025-01-01` to `2026-12-31`), 2 branches, 30 menu items, 24 ingredients.
- **Reproducibility**: Fixed NumPy seed `20260101`.
- **Target variable**: `units_sold` in `daily_item_sales.csv`.

## Files
1. `daily_item_sales.csv` (43,800 rows): `date`, `restaurant_id`, `branch_id`, `menu_item_id`, `units_sold`, `unit_price`, `revenue` (`round(units_sold * unit_price * (1 - discount_percentage / 100), 2)`), `discount_percentage`, `promotion_active`, `day_of_week` (0=Mon..6=Sun), `is_weekend`, `month`, `season`, `holiday_indicator`.
2. `branches.csv` (2 rows): Branch metadata and demand multipliers.
3. `menu_items.csv` (30 rows): Menu catalog with category, daypart (`lunch`/`dinner`/`all_day`), price, cost.
4. `ingredients.csv` (24 rows): Ingredient costs, units, and reorder levels.
5. `recipes.csv`: Menu-item-to-ingredient BOM (`quantity_per_unit`).
6. `daily_inventory.csv`: Daily branch-ingredient opening, received, used, closing stock, and `low_stock_flag`.
7. `daily_waste.csv`: Daily waste quantities, deterministic costs (`waste_qty * unit_cost`), and reasons.
8. `daily_expenses.csv`: Daily operational expenses by branch and category.
9. `promotions.csv`: Scheduled promotional campaigns with discount % and demand lift.
10. `generation_metadata.json`: Row counts, file sizes, total folder size (< 20 MB), and validation checks.
