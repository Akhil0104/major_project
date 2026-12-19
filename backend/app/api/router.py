from fastapi import APIRouter

from app.api.auth import router as auth_router
from app.api.bi_analytics import router as bi_analytics_router
from app.api.branches import router as branches_router
from app.api.chart_analytics import router as chart_analytics_router
from app.api.copilot import global_router as global_copilot_router
from app.api.copilot import router as copilot_router
from app.api.data_ingestion import router as data_ingestion_router
from app.api.excel_import import router as excel_import_router
from app.api.expenses import router as expenses_router
from app.api.forecast import router as forecast_router
from app.api.health import router as health_router
from app.api.intelligence import router as intelligence_router
from app.api.inventory import router as inventory_router
from app.api.inventory_alerts import router as inventory_alerts_router
from app.api.memberships import router as memberships_router
from app.api.menu import router as menu_router
from app.api.menu_categories import router as menu_categories_router
from app.api.ml import router as ml_router
from app.api.orders import router as orders_router
from app.api.procurement import router as procurement_router
from app.api.restaurants import router as restaurants_router
from app.api.sales import router as sales_router
from app.api.waste import router as waste_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(restaurants_router)
api_router.include_router(memberships_router)
api_router.include_router(branches_router)
api_router.include_router(inventory_router)
api_router.include_router(inventory_alerts_router)
api_router.include_router(procurement_router)
api_router.include_router(expenses_router)
api_router.include_router(intelligence_router)
api_router.include_router(orders_router)
api_router.include_router(sales_router)
api_router.include_router(waste_router)
api_router.include_router(forecast_router)
api_router.include_router(menu_router)
api_router.include_router(menu_categories_router)
api_router.include_router(ml_router)
api_router.include_router(bi_analytics_router)
api_router.include_router(copilot_router)
api_router.include_router(global_copilot_router)
api_router.include_router(data_ingestion_router)
api_router.include_router(excel_import_router)
api_router.include_router(chart_analytics_router)
