import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_transaction_lifecycle_and_balance_tracking(
    client: AsyncClient, auth_headers: dict
):
    # 1. Create a bank account with initial balance 50,000
    acc_resp = await client.post(
        "/api/accounts",
        headers=auth_headers,
        json={
            "name": "Main Checking",
            "bank_name": "Chase",
            "account_type": "savings",
            "account_number": "111122223333",
            "balance": 50000.0,
        },
    )
    assert acc_resp.status_code == 201
    account_id = acc_resp.json()["id"]

    # 2. Create a credit card with outstanding 0
    card_resp = await client.post(
        "/api/credit-cards",
        headers=auth_headers,
        json={
            "card_name": "Sapphire Reserve",
            "provider": "Chase",
            "last_four": "9999",
            "credit_limit": 100000.0,
            "outstanding_amount": 0.0,
            "billing_date": 20,
            "payment_due_date": 10,
        },
    )
    assert card_resp.status_code == 201
    card_id = card_resp.json()["id"]

    # 3. Get category ID for Food & Dining and Salary
    cats_resp = await client.get("/api/categories", headers=auth_headers)
    cats = cats_resp.json()
    food_cat_id = next(c["id"] for c in cats if c["name"] == "Food & Dining")
    salary_cat_id = next(c["id"] for c in cats if c["name"] == "Salary")

    # 4. Create an Expense on Bank Account -> 2,000
    tx_exp_acc = await client.post(
        "/api/transactions",
        headers=auth_headers,
        json={
            "title": "Dinner with friends",
            "amount": 2000.0,
            "type": "expense",
            "category_id": food_cat_id,
            "account_id": account_id,
        },
    )
    assert tx_exp_acc.status_code == 201
    tx_exp_id = tx_exp_acc.json()["id"]
    assert tx_exp_acc.json()["account_name"] == "Main Checking"

    # Check that bank account balance decreased to 48,000
    acc_check = await client.get(f"/api/accounts/{account_id}", headers=auth_headers)
    assert acc_check.json()["balance"] == 48000.0

    # 5. Create an Income on Bank Account -> 10,000
    tx_inc = await client.post(
        "/api/transactions",
        headers=auth_headers,
        json={
            "title": "Monthly Salary",
            "amount": 10000.0,
            "type": "income",
            "category_id": salary_cat_id,
            "account_id": account_id,
        },
    )
    assert tx_inc.status_code == 201

    # Check bank account balance increased to 58,000
    acc_check2 = await client.get(f"/api/accounts/{account_id}", headers=auth_headers)
    assert acc_check2.json()["balance"] == 58000.0

    # 6. Create an Expense on Credit Card -> 5,000
    tx_card_exp = await client.post(
        "/api/transactions",
        headers=auth_headers,
        json={
            "title": "Online Electronics Order",
            "amount": 5000.0,
            "type": "expense",
            "category_id": food_cat_id,
            "credit_card_id": card_id,
        },
    )
    assert tx_card_exp.status_code == 201

    # Check credit card outstanding increased to 5,000
    card_check = await client.get(f"/api/credit-cards/{card_id}", headers=auth_headers)
    assert card_check.json()["outstanding_amount"] == 5000.0
    assert card_check.json()["available_limit"] == 95000.0

    # 7. Invalid transaction: Income on credit card (should fail validation)
    invalid_tx = await client.post(
        "/api/transactions",
        headers=auth_headers,
        json={
            "title": "Invalid Income",
            "amount": 1000.0,
            "type": "income",
            "category_id": salary_cat_id,
            "credit_card_id": card_id,
        },
    )
    assert invalid_tx.status_code == 422

    # 8. List transactions with pagination and filters
    tx_list = await client.get(
        "/api/transactions?type=expense&limit=10", headers=auth_headers
    )
    assert tx_list.status_code == 200
    paginated = tx_list.json()
    assert paginated["total"] == 2
    assert len(paginated["items"]) == 2

    # 9. Update transaction: change amount from 2000 to 3000
    up_tx = await client.patch(
        f"/api/transactions/{tx_exp_id}",
        headers=auth_headers,
        json={"amount": 3000.0},
    )
    assert up_tx.status_code == 200
    # Bank balance should now be 57,000 (was 58,000 before update, now extra 1,000 deducted)
    acc_check3 = await client.get(f"/api/accounts/{account_id}", headers=auth_headers)
    assert acc_check3.json()["balance"] == 57000.0

    # 10. Delete transaction: deleting the 3000 expense should restore balance to 60,000
    del_tx = await client.delete(
        f"/api/transactions/{tx_exp_id}", headers=auth_headers
    )
    assert del_tx.status_code == 200
    acc_check4 = await client.get(f"/api/accounts/{account_id}", headers=auth_headers)
    assert acc_check4.json()["balance"] == 60000.0


@pytest.mark.asyncio
async def test_failed_transaction_update_preserves_balance(
    client: AsyncClient, auth_headers: dict
):
    acc_resp = await client.post(
        "/api/accounts",
        headers=auth_headers,
        json={
            "name": "Safe Checking",
            "bank_name": "Chase",
            "account_type": "savings",
            "account_number": "999988887777",
            "balance": 10000.0,
        },
    )
    assert acc_resp.status_code == 201
    account_id = acc_resp.json()["id"]

    cats_resp = await client.get("/api/categories", headers=auth_headers)
    food_cat_id = next(c["id"] for c in cats_resp.json() if c["name"] == "Food & Dining")

    tx_resp = await client.post(
        "/api/transactions",
        headers=auth_headers,
        json={
            "title": "Lunch",
            "amount": 500.0,
            "type": "expense",
            "category_id": food_cat_id,
            "account_id": account_id,
        },
    )
    assert tx_resp.status_code == 201
    tx_id = tx_resp.json()["id"]

    # Invalid category_id should return 400 and leave balance untouched (9500.0)
    bad_cat_resp = await client.patch(
        f"/api/transactions/{tx_id}",
        headers=auth_headers,
        json={"category_id": "not-an-object-id"},
    )
    assert bad_cat_resp.status_code == 400

    acc_check = await client.get(f"/api/accounts/{account_id}", headers=auth_headers)
    assert acc_check.json()["balance"] == 9500.0


@pytest.mark.asyncio
async def test_account_transfer_and_credit_card_bill_payment(
    client: AsyncClient, auth_headers: dict
):
    # 1. Create two bank accounts and a credit card
    src_resp = await client.post(
        "/api/accounts",
        headers=auth_headers,
        json={
            "name": "Salary Account",
            "bank_name": "HDFC",
            "account_type": "savings",
            "account_number": "111100001111",
            "balance": 50000.0,
        },
    )
    assert src_resp.status_code == 201
    src_id = src_resp.json()["id"]

    dst_resp = await client.post(
        "/api/accounts",
        headers=auth_headers,
        json={
            "name": "Savings Vault",
            "bank_name": "ICICI",
            "account_type": "savings",
            "account_number": "222200002222",
            "balance": 10000.0,
        },
    )
    assert dst_resp.status_code == 201
    dst_id = dst_resp.json()["id"]

    card_resp = await client.post(
        "/api/credit-cards",
        headers=auth_headers,
        json={
            "card_name": "Millennia",
            "provider": "HDFC",
            "last_four": "1234",
            "credit_limit": 100000.0,
            "outstanding_amount": 12000.0,
            "billing_date": 15,
            "payment_due_date": 5,
        },
    )
    assert card_resp.status_code == 201
    card_id = card_resp.json()["id"]

    # 2. Validation: same account transfer should fail (422)
    same_acc_resp = await client.post(
        "/api/transactions",
        headers=auth_headers,
        json={
            "title": "Self Transfer",
            "amount": 1000.0,
            "type": "transfer",
            "account_id": src_id,
            "to_account_id": src_id,
        },
    )
    assert same_acc_resp.status_code == 422

    # 3. Account-to-account transfer: 15,000 from Salary -> Savings Vault
    a2a_resp = await client.post(
        "/api/transactions",
        headers=auth_headers,
        json={
            "title": "Move to Savings",
            "amount": 15000.0,
            "type": "transfer",
            "account_id": src_id,
            "to_account_id": dst_id,
        },
    )
    assert a2a_resp.status_code == 201
    a2a_data = a2a_resp.json()
    assert a2a_data["type"] == "transfer"
    assert a2a_data["to_account_id"] == dst_id
    assert a2a_data["to_account_name"] == "Savings Vault"

    assert (await client.get(f"/api/accounts/{src_id}", headers=auth_headers)).json()["balance"] == 35000.0
    assert (await client.get(f"/api/accounts/{dst_id}", headers=auth_headers)).json()["balance"] == 25000.0

    # 4. Credit Card Bill Payment: 12,000 from Salary -> Millennia
    cc_pay_resp = await client.post(
        "/api/transactions",
        headers=auth_headers,
        json={
            "title": "Pay Millennia Bill",
            "amount": 12000.0,
            "type": "transfer",
            "account_id": src_id,
            "to_credit_card_id": card_id,
        },
    )
    assert cc_pay_resp.status_code == 201
    cc_pay_id = cc_pay_resp.json()["id"]
    assert cc_pay_resp.json()["to_credit_card_id"] == card_id
    assert cc_pay_resp.json()["to_credit_card_name"] == "Millennia"

    assert (await client.get(f"/api/accounts/{src_id}", headers=auth_headers)).json()["balance"] == 23000.0
    assert (await client.get(f"/api/credit-cards/{card_id}", headers=auth_headers)).json()["outstanding_amount"] == 0.0

    # 5. Dashboard summary should NOT count transfers as income or expense
    summary_resp = await client.get("/api/dashboard/summary", headers=auth_headers)
    assert summary_resp.status_code == 200
    assert summary_resp.json()["total_income"] == 0.0
    assert summary_resp.json()["total_expenses"] == 0.0

    # 6. Deleting the credit card bill payment should revert both balances
    del_resp = await client.delete(f"/api/transactions/{cc_pay_id}", headers=auth_headers)
    assert del_resp.status_code == 200
    assert (await client.get(f"/api/accounts/{src_id}", headers=auth_headers)).json()["balance"] == 35000.0
    assert (await client.get(f"/api/credit-cards/{card_id}", headers=auth_headers)).json()["outstanding_amount"] == 12000.0
