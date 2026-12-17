from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.tenancy import (
    BranchCreate,
    BranchListResponse,
    BranchResponse,
    BranchUpdate,
)
from app.services.branches import (
    create_restaurant_branch,
    get_restaurant_branch_or_404,
    list_restaurant_branches,
    update_restaurant_branch,
)
from app.services.restaurants import (
    get_membership_for_user,
    require_branch_access,
    require_restaurant_role,
)

router = APIRouter(prefix="/restaurants/{restaurant_id}/branches", tags=["branches"])


@router.get("", response_model=BranchListResponse)
def list_branches(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    is_active: bool | None = None,
    search: str | None = None,
) -> BranchListResponse:
    membership = get_membership_for_user(session, current_user.id, restaurant_id)
    branches = list_restaurant_branches(
        session,
        restaurant_id,
        is_active=is_active,
        search=search,
    )
    if membership.branch_id is not None:
        branches = [b for b in branches if b.id == membership.branch_id]
    return BranchListResponse(
        items=[BranchResponse.model_validate(branch) for branch in branches]
    )


@router.post("", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
def create_branch(
    restaurant_id: UUID,
    payload: BranchCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> BranchResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner", "manager"},
        detail="This restaurant role cannot manage branches.",
    )
    membership = get_membership_for_user(session, current_user.id, restaurant_id)
    if membership.branch_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Branch-scoped managers cannot create new branches.",
        )
    branch = create_restaurant_branch(session, restaurant_id, payload)
    return BranchResponse.model_validate(branch)


@router.get("/{branch_id}", response_model=BranchResponse)
def get_branch(
    restaurant_id: UUID,
    branch_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> BranchResponse:
    require_branch_access(session, current_user.id, restaurant_id, branch_id)
    branch = get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    return BranchResponse.model_validate(branch)


@router.patch("/{branch_id}", response_model=BranchResponse)
def update_branch(
    restaurant_id: UUID,
    branch_id: UUID,
    payload: BranchUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> BranchResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner", "manager"},
        detail="This restaurant role cannot manage branches.",
    )
    require_branch_access(session, current_user.id, restaurant_id, branch_id)
    branch = update_restaurant_branch(session, restaurant_id, branch_id, payload)
    return BranchResponse.model_validate(branch)
