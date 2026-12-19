# BizMind Platform Knowledge Base & FAQ Guide

## Section: authentication-and-roles
- Title: Login, Session Persistence, Forgot Password, Two-Step Verification & Role-Based Access
- Roles: owner, manager, analyst
- Routes: /profile | Open Profile & Security | Manage profile, email verification, and 2FA; /settings | Open Settings | Workspace settings & readiness (Owner only); /users | Open Users & Roles | Manage Manager & Analyst access (Owner only)
- Keywords: login, sign in, password, forgot password, otp, session, expired, refresh token, cookie, two factor, 2fa, recovery code, smtp, role, owner, manager, analyst, permission, access, profile, account
- Content:
  BizMind uses Role-Based Access Control with three backend-enforced roles:
  1. **OWNER**: Full control across all restaurants, branches, operations, analytics, financial reports, Intelligence Radar, Users & Roles (`/users`), and Settings (`/settings`).
  2. **MANAGER**: Operational access to assigned restaurants/branches across Menu (`/menu`), Sales (`/sales`), Import (`/data`), Orders (`/orders`), Inventory (`/inventory`), Suppliers & Purchases (`/suppliers`, `/purchases`), Waste & Expenses (`/waste`, `/expenses`), Analytics (`/analytics`), Intelligence Radar (`/ai-insights`), and Notifications (`/notifications`). Cannot manage Users or Owner Settings.
  3. **ANALYST**: Read-only analytical access across Dashboard (`/dashboard`), Analytics (`/analytics`, `/menu-profitability`, `/forecasts`, `/ingredient-planner`, `/reports`), Sales Overview (`/sales`), Intelligence Radar (`/ai-insights`), and AI Copilot. Analysts cannot edit inventory, approve purchase orders, record waste, or access `/users`, `/settings`, or `/data`.
  Sessions stay signed in using short-lived access tokens paired with rotating HttpOnly refresh cookies (`/api/v1/auth/refresh`), so reloading or switching pages keeps you logged in securely.
  Forgot Password uses a 3-step email OTP flow verified server-side. Two-Step Verification supports both 6-digit email OTPs and 8-character single-use backup recovery codes (`XXXX-XXXX`), and requires SMTP configuration before enabling.

## Section: executive-dashboard
- Title: Executive Dashboard, Live KPIs & BI Charts
- Roles: owner, manager, analyst
- Routes: /dashboard | Open Dashboard | View live KPIs & BI charts; /analytics | Open Analytics | Detailed business intelligence
- Keywords: dashboard, kpi, revenue, orders, gross profit, food cost, waste percentage, average order value, aov, overview, unavailable, metric, profit margin, bi suite
- Content:
  The Dashboard (`/dashboard`) displays real PostgreSQL metrics filtered by your selected restaurant, branch, and date preset (`Today`, `7d`, `30d`, `90d`, `Custom`):
  - **Total Revenue & Orders**: Computed from active non-voided `sales_lines` and `completed` orders.
  - **Gross Profit & COGS**: `Gross Profit = Total Food Revenue - COGS`, where `COGS = SUM(recipe ingredient cost per serving × quantity sold)` normalized by `Recipe.yield_quantity`. If recipes or ingredient costs are missing, BizMind honestly shows `Unavailable` instead of inventing numbers.
  - **Food Cost %**: `(COGS / Food Revenue) × 100`. Health bands: Healthy (`< 28%`), Monitor (`28–35%`), High (`> 35%`).
  - **Food Waste %**: `(Recorded Waste Cost / Total Revenue) × 100` (without double-counting in COGS).
  - **Recent Orders & Purchase Activity**: Live links to recent orders (`/orders`) and purchase orders (`/purchases`).

## Section: restaurants-and-branches
- Title: Restaurants, Multi-Branch Switching & Workspace Isolation
- Roles: owner, manager, analyst
- Routes: /restaurants | Open Restaurants | Manage business workspaces (Owner only); /branches | Open Branches | View or manage restaurant branches
- Keywords: restaurant, branch, workspace, switch, currency, timezone, inr, usd, multi-branch, harborfront, banjara, jubilee, inactive
- Content:
  Every record in BizMind is strictly tenant-isolated by `restaurant_id` and branch-scoped where applicable.
  Use the top header dropdowns to switch active Restaurant (for example **Spice Garden – Indian Restaurant** or **Spice & Ember Kitchen**), Branch (`All branches` or a specific branch), and Date Range.
  Owners can create or edit restaurants on `/restaurants` (`Owner only`) and create, rename, or activate/deactivate branches on `/branches`.

## Section: menu-and-recipes
- Title: Menu Management, Categories & Recipe Costing
- Roles: owner, manager, analyst
- Routes: /menu | Open Menu Management | Browse items & merged categories; /ingredients | Open Ingredients | View or update ingredient costs & stock; /menu-profitability | Open Menu Profitability | Stars, Plowhorses, Puzzles & Dogs
- Keywords: menu, category, categories, dish, item, price, recipe, ingredient cost, profitability, margin, popular, top selling, low performing, star, plowhorse, puzzle, dog
- Content:
  Menu categories and menu items are managed together in Menu Management (`/menu`). Selecting a restaurant displays only that restaurant's menu items and categories.
  Each menu item links to its Recipe Bill of Materials (`/menu-items/{id}`), combining ingredients from `/ingredients` with `unit_cost` and `yield_quantity` to compute per-serving cost, contribution margin, and Menu Engineering quadrants (`Star`, `Plowhorse`, `Puzzle`, `Dog`) inside `/menu-profitability`.
  Owners and Managers can add/edit items and categories; Analysts receive read-only inspection access.

## Section: sales-orders-and-import
- Title: Sales Management, Orders, Edit/Void Rules & CSV/Excel Data Import
- Roles: owner, manager, analyst
- Routes: /sales | Open Sales Management | View sales overview & transactions; /orders | Open Orders | Track dine-in & takeaway orders; /data | Open Sales Import | Upload CSV or multi-sheet Excel files
- Keywords: sales, sale, transaction, order, import, csv, excel, xlsx, upload, dry run, void, edit, delete, duplicate, mapping, worksheet
- Content:
  Sales Management (`/sales`) combines Sales Overview, Sales Transactions, and Import Sales Data (`/data`):
  - **Transactions & Safety**: Eligible manual/imported sales can be edited or soft-voided by Owners/Managers with audit trail logging. Order-settled sales are protected so financial history stays consistent with `/orders`.
  - **CSV & Excel Import** (`/data`, Owner/Manager only): Supports `.csv` and multi-sheet `.xlsx` workbooks, sheet selection, live preview, flexible column mapping, duplicate detection via file SHA-256 hash, dry-run validation before commit, and row-level error reporting without partial corrupt imports.

## Section: inventory-and-low-stock-alerts
- Title: Inventory Balances, Stock Movements & Automatic Low-Stock Alerts
- Roles: owner, manager, analyst
- Routes: /inventory | Open Inventory | Check branch stock & record adjustments; /notifications | Open Alerts Inbox | View low-stock & critical alerts; /ingredient-planner | Open Ingredient Planner | View forecast stock requirements
- Keywords: inventory, stock, low stock, critical stock, out of stock, alert, notification, transfer, adjustment, shortage, replenish, threshold, 5 units
- Content:
  Branch inventory (`/inventory`) tracks live on-hand ingredient stock (`BranchIngredientStock`) driven by `InventoryTransaction` audit entries (`purchase_receipt`, `sale_deduction`, `waste`, `adjustment`, `transfer_in`, `transfer_out`, `return`).
  **Automatic Low-Stock Alert System**:
  Whenever stock changes and drops to **5 units or less**, BizMind creates or updates a branch-scoped operational alert visible in the Notifications bell (`/notifications`) for **Owners** and assigned **Managers** (Analysts do not receive operational stock alerts):
  - `3–5 units`: **LOW_STOCK_WARNING**
  - `1–2 units`: **CRITICAL_STOCK**
  - `0 units`: **OUT_OF_STOCK**
  Replenishing stock above threshold automatically marks the alert resolved while preserving history.

## Section: suppliers-and-procurement
- Title: Suppliers, Purchase Orders, Approvals, Partial Receiving & Expense Sync
- Roles: owner, manager, analyst
- Routes: /purchases | Open Purchase Orders | Create, approve, receive & track POs; /suppliers | Open Suppliers | Manage vendor catalog & unit prices
- Keywords: supplier, vendor, purchase, purchase order, po, approve, approval, reject, submit, receive, partially received, cancel, tax, payment status, paid, unpaid, reorder
- Content:
  Procurement connects `/suppliers` (vendor contacts, SKUs, lead times, preferred flags) with Purchase Orders (`/purchases`):
  1. **Lifecycle**: `draft` -> `pending_approval` (Request approval) -> `approved` -> `submitted` / `ordered` -> `partially_received` -> `received` (or `rejected`/`cancelled`).
  2. **Inventory & Finance Safety**: Creating, approving, submitting, or cancelling a PO **never** alters stock. Inventory increases **only** when physical receipt quantities are confirmed (`Receive`).
  3. **Expense Sync**: Confirming a receipt automatically records a linked `Ingredients & Procurement` entry in `/expenses` (`purchase_order_id`), keeping P&L expenses synchronized. PO tax amount and payment status (`unpaid`, `partial`, `paid`) are tracked directly on each PO.

## Section: waste-and-expenses
- Title: Food Waste Categories, Preparation Observations & Operational Expenses
- Roles: owner, manager, analyst
- Routes: /waste | Open Waste Tracking | Log food waste & prep observations; /expenses | Open Expenses | Track Rent, Utilities, Wages & Procurement spend
- Keywords: waste, spoilage, expired, over preparation, damaged, unsold, preparation mistakes, prep, discard, expense, expenses, rent, utilities, payroll, profit, loss
- Content:
  Food Waste (`/waste`) records discarded ingredients or items across six structured categories: `over_preparation`, `expired`, `spoilage`, `preparation_mistakes`, `damaged`, and `unsold`.
  When a branch and ingredient are linked, logging waste automatically deducts ingredient stock once via an `InventoryTransaction(movement_type="waste")` and computes estimated waste cost (`quantity × ingredient unit_cost`). Daily preparation observations (`>= 14` days) power Smart Preparation Suggestions.
  Expenses (`/expenses`) tracks Rent, Staff Wages, Utilities, Packaging, Delivery Commission, and Ingredients & Procurement, feeds BI Profit & Loss charts, and supports audit-safe voiding.

## Section: analytics-forecasting-and-reports
- Title: Unified Analytics, Demand Forecasting, Ingredient Planning & Exports
- Roles: owner, manager, analyst
- Routes: /analytics | Open Analytics | Complete Business Overview charts; /forecasts | Open Demand Forecasting | Run baseline or ML demand projections; /ingredient-planner | Open Ingredient Planner | Compare stock vs predicted demand; /reports | Open Reports | Export CSV & Excel operational reports
- Keywords: analytics, report, reports, export, excel, csv, forecast, forecasting, demand, prediction, ml, machine learning, backtest, mae, rmse, growth, customer, payment, peak hours, trend
- Content:
  Analytics (`/analytics`) unifies five modules in one tabbed interface:
  1. **Business Overview** (`/analytics`): KPI summary + 14 live charts (Revenue Trend, Order Volume, Category Sales, Top Items, Payment Methods/Statuses, Branch Performance, Sales Forecast vs Actual, Inventory Status, Ingredient Consumption, Waste Trends & Categories, Menu Engineering, Peak Business Hours, Anomalies, Expenses & P&L).
  2. **Menu Profitability** (`/menu-profitability`): Recipe-backed margins, COGS, Food Cost %, and quadrant breakdown.
  3. **Demand Forecasting** (`/forecasts`): Chronological baselines (`daily_average`, `day_of_week`) requiring sufficient recorded sales coverage (`>= 24` of last 28 days) plus trained scikit-learn `HistGradientBoostingRegressor` ML forecasts with MAE/RMSE accuracy metrics—never inventing fake accuracy when history is insufficient.
  4. **Ingredient Planning** (`/ingredient-planner`): Translates forecasted dish demand into ingredient needs, highlights shortages, and links to `/purchases` (never auto-placing orders).
  5. **Reports** (`/reports`): Sales, inventory, menu, and branch reports with CSV and `.xlsx` export.

## Section: intelligence-radar-and-copilot
- Title: Intelligence Radar, Root Cause Analysis & BizMind AI Assistant
- Roles: owner, manager, analyst
- Routes: /ai-insights | Open Intelligence Radar | Inspect anomalies & root causes; /recommendations | Open Recommendations | Prioritized operational actions
- Keywords: intelligence radar, anomaly, anomalies, root cause, rca, why did sales drop, alert, recommendation, copilot, ai assistant, rag, llm, openrouter, fallback
- Content:
  Intelligence Radar (`/ai-insights`) detects unusual drops or spikes across revenue, orders, inventory, and expenses using statistical rules + `IsolationForest` ML anomaly detection (`business_anomalies`). Owners and Managers can inspect full evidence modals and Acknowledge or Resolve anomalies.
  The global floating **BizMind AI Assistant** connects **LangGraph**, **PostgreSQL operational evidence**, **role-aware FAQ RAG**, and **multi-agent Root Cause Analysis** (`sales`, `inventory`, `waste`, `customer`, `finance`, `marketing`, `forecast` agents) with OpenRouter LLM synthesis—never fabricating metrics and always providing direct role-safe page redirect links.
