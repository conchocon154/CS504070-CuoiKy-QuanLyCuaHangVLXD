"""Ma trận phân quyền theo endpoint: kiểm tra bảng POLICY, không cần chạy service nào."""

import pytest

from common.security import POLICY, ROLES, AuthError, authorize, required_roles
from tests.conftest import auth_header


@pytest.mark.parametrize("service,method,path,expected", [
    ("purchasing", "POST", "/orders", {"MUA_HANG"}),
    ("purchasing", "POST", "/orders/12/confirm", {"MUA_HANG"}),
    ("purchasing", "POST", "/orders/12/approve", {"QUAN_LY"}),
    ("purchasing", "POST", "/orders/12/receive", {"THU_KHO"}),
    ("sales", "POST", "/orders/3/ship", {"THU_KHO"}),
    ("sales", "POST", "/orders/3/submit", {"BAN_HANG"}),
    ("inventory", "POST", "/movements/issue", {"THU_KHO"}),
    ("auth", "POST", "/auth/users", set()),  # rỗng: chỉ ADMIN
])
def test_write_rules_match_business_roles(service, method, path, expected):
    assert required_roles(service, method, path) == expected


def test_admin_is_not_listed_but_passes_every_rule():
    # ADMIN là vai trò tổng: không xuất hiện trong bảng POLICY nhưng qua được mọi quy tắc
    for rules in POLICY.values():
        for _, _, roles in rules:
            assert "ADMIN" not in roles
            assert authorize(auth_header("ADMIN")["Authorization"], roles)["role"] == "ADMIN"


def test_business_role_outside_rule_is_rejected():
    with pytest.raises(AuthError) as e:
        authorize(auth_header("BAN_HANG")["Authorization"], required_roles("purchasing", "POST", "/orders/1/approve"))
    assert e.value.status == 403


def test_unknown_write_defaults_to_admin_only():
    # Thao tác ghi không có quy tắc nào khớp thì chỉ ADMIN được làm (từ chối mặc định)
    assert required_roles("sales", "DELETE", "/orders/1") == set()
    assert required_roles("purchasing", "PUT", "/orders/1/receive") == set()


def test_plain_reads_need_only_a_token():
    assert required_roles("purchasing", "GET", "/orders") is None
    assert required_roles("sales", "GET", "/orders/9/events") is None


def test_reports_restricted_to_management_and_accounting():
    assert required_roles("reporting", "GET", "/reports/abc") == {"QUAN_LY", "KE_TOAN"}


@pytest.mark.parametrize("role", ["THU_KHO", "MUA_HANG", "BAN_HANG"])
def test_operational_roles_cannot_read_reports(role):
    assert role not in required_roles("reporting", "GET", "/reports/overview")


def test_every_rule_uses_known_roles():
    for rules in POLICY.values():
        for _, _, roles in rules:
            assert roles <= set(ROLES)
