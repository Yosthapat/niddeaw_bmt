from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import db_errors
from app.config import get_settings
from app.middleware.activity_log import AdminActivityLogMiddleware
from app.middleware.body_limit import BodyLimitMiddleware
from app.middleware.tournament_cache import TournamentCacheMiddleware
from app.middleware.unhandled_errors import UnhandledErrorsMiddleware
from app.routers import line, line_credit, line_match, line_pass, line_tournament, quests
from app.routers.admin import achievements_admin as admin_achievements
from app.routers.admin import activity_log as admin_activity_log
from app.routers.admin import auth as admin_auth
from app.routers.admin import backup as admin_backup
from app.routers.admin import billing as admin_billing
from app.routers.admin import checkins as admin_checkins
from app.routers.admin import credit_admin as admin_credit
from app.routers.admin import expenses as admin_expenses
from app.routers.admin import line_admin as admin_line
from app.routers.admin import matchmaking as admin_matchmaking
from app.routers.admin import other_income as admin_other_income
from app.routers.admin import players_admin
from app.routers.admin import sessions as admin_sessions
from app.routers.admin import settings as admin_settings
from app.routers.admin import sheets as admin_sheets
from app.routers.admin import shop_admin as admin_shop
from app.routers.admin import slip_checks as admin_slip_checks
from app.routers.admin import sponsors_admin as admin_sponsors
from app.routers.admin import stats_audit_admin as admin_stats_audit
from app.routers.admin import tournament as admin_tournament
from app.routers.public import (
    achievements,
    credit_cards,
    hall_of_fame,
    live,
    matches,
    pass_styles,
    players,
    ranking,
    seasons,
    shop,
    sponsors,
    tournament,
    wallet,
)

app = FastAPI(title="นิดเดียว Badminton Club API")
db_errors.register(app)

settings = get_settings()
app.add_middleware(TournamentCacheMiddleware)
app.add_middleware(AdminActivityLogMiddleware)
# Added after the activity log and before CORS, so it sits between them: a
# crash is turned into a 500 inside CORSMiddleware and keeps its headers.
app.add_middleware(UnhandledErrorsMiddleware)
# Also inside CORS: an oversized body is refused before anything reads it.
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # The frontend is served from Cloudflare Pages and this API from
    # Render, so every call is cross-origin — and a browser hides all but
    # the CORS-safelisted response headers from JS. Retry-After is not on
    # that list, so without naming it here the login screen cannot read
    # how long a 429 lockout lasts and can only guess.
    expose_headers=["Retry-After"],
)

app.include_router(players.router)
app.include_router(ranking.router)
app.include_router(hall_of_fame.router)
app.include_router(achievements.router)
app.include_router(matches.router)
app.include_router(live.router)
app.include_router(seasons.router)
app.include_router(sponsors.router)
app.include_router(credit_cards.router)
app.include_router(wallet.router)
app.include_router(pass_styles.router)
app.include_router(shop.router)
app.include_router(tournament.router)
app.include_router(line.router)
app.include_router(line_credit.router)
app.include_router(line_pass.router)
app.include_router(line_match.router)
app.include_router(line_tournament.router)
app.include_router(quests.public)
app.include_router(quests.line)
app.include_router(quests.admin)

app.include_router(admin_auth.router)
app.include_router(admin_sessions.router)
app.include_router(admin_checkins.router)
app.include_router(players_admin.router)
app.include_router(admin_settings.router)
app.include_router(admin_matchmaking.router)
app.include_router(admin_billing.router)
app.include_router(admin_expenses.router)
app.include_router(admin_other_income.router)
app.include_router(admin_activity_log.router)
app.include_router(admin_stats_audit.router)
app.include_router(admin_sponsors.router)
app.include_router(admin_achievements.router)
app.include_router(admin_shop.router)
app.include_router(admin_backup.router)
app.include_router(admin_sheets.router)
app.include_router(admin_line.router)
app.include_router(admin_credit.router)
app.include_router(admin_slip_checks.router)
app.include_router(admin_tournament.router)
app.include_router(admin_sheets.internal)


@app.get("/health")
def health() -> dict[str, str]:
    """Trivial liveness check — no DB dependency, so cron-job.org anti-cold-start
    pings don't fail on transient Supabase hiccups."""
    return {"status": "ok"}
