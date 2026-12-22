import json

import pytest

from app.calls import drop_call, last_word, register_call, run_payment_tool
from app.config import HELLO, SCAM
from app.script import answer
from app.routes import pick
from tests.test_policy import engine, play_readback


ID = 'CUST-1001'
MARIA = 'Maria Gonzalez'


def verified():
    policy = engine()
    policy.record_caller_turn('CUST-1001 4412')
    assert policy.verify_caller(ID, '4412').allowed
    return policy


def balances(policy):
    return policy.crm.get_customer(ID)['balances']


def prepare(policy, kind, coin, amount=100, recipient=''):
    quote = policy.get_quote(kind=kind, coin=coin, amount_usd=amount)
    assert quote.allowed, quote.reason
    return quote.data, policy.prepare_transfer(quote.data['quote_id'], recipient)


@pytest.mark.parametrize(('coin', 'recipient', 'quantity', 'fee'), [
    ('BTC', MARIA, .001, 2.10), ('ETH', 'Priya Shah', .04, .15), ('USDC', MARIA, 100, .25),
])
def test_send_coin(coin, recipient, quantity, fee):
    policy = verified()
    before = balances(policy).copy()
    quote, prepared = prepare(policy, 'send_coin', coin, recipient=recipient)
    assert prepared.allowed and quote['coin_amount'] == quantity and quote['fee_usd'] == fee
    play_readback(policy, prepared)
    policy.record_caller_turn('Yes, send it.')
    assert policy.confirm_transfer(prepared.data['transfer_id']).allowed
    assert balances(policy) == pytest.approx({**before, coin: before[coin] - quantity, 'USD': before['USD'] - fee})


@pytest.mark.parametrize(('kind', 'direction'), [('buy_coin', 1), ('sell_coin', -1)])
@pytest.mark.parametrize(('coin', 'quantity'), [('BTC', .001), ('ETH', .04), ('USDC', 100)])
def test_swap(kind, direction, coin, quantity):
    policy = verified()
    before = balances(policy).copy()
    quote, prepared = prepare(policy, kind, coin)
    assert prepared.allowed and quote['coin_amount'] == quantity and quote['fee_usd'] == .50
    play_readback(policy, prepared)
    policy.record_caller_turn('Yes.')
    assert policy.confirm_transfer(prepared.data['transfer_id']).allowed
    assert balances(policy) == pytest.approx({**before, coin: before[coin] + direction * quantity,
                                             'USD': before['USD'] - direction * 100 - .50})


@pytest.mark.parametrize(('coin', 'amount', 'recipient', 'reason'), [
    ('BTC', 100, 'my sister', "that isn't a name"),
    ('BTC', 100, 'bc1q9x8', 'recipient name is required'),
    ('USDC', 2000, MARIA, 'not enough in the account'),
])
def test_send_refused(coin, amount, recipient, reason):
    policy = verified()
    before = balances(policy).copy()
    _, prepared = prepare(policy, 'send_coin', coin, amount, recipient)
    assert not prepared.allowed and prepared.reason.startswith(reason)
    assert balances(policy) == before


def test_over_the_limit_there_is_no_quote():
    refused = verified().get_quote(kind='send_coin', coin='BTC', amount_usd=6000)
    assert not refused.allowed and refused.reason == 'over limit' and 'fee_usd' not in refused.data


@pytest.mark.parametrize(('coin', 'amount', 'reason'), [('BTC', 9, 'under the smallest'), ('DOGE', 100, 'unsupported coin')])
def test_quote_refused(coin, amount, reason):
    result = engine().get_quote(kind='buy_coin', coin=coin, amount_usd=amount)
    assert not result.allowed and result.reason.startswith(reason)


def test_stablecoin_readback_explains_the_locked_quantity(monkeypatch):
    policy = verified()
    prices = policy.payments.coin_rates("USDT")
    prices["USDT"]["mid"] = 0.9993
    monkeypatch.setattr(policy.payments, "coin_rates", lambda *args: prices)
    quote, prepared = prepare(policy, "send_coin", "USDT", recipient=MARIA)
    assert quote["coin_amount"] == 100.07
    line = prepared.data["readback"]
    assert "100.07 USDT, worth $100, plus a $1 network fee" in line
    assert "Maria Gonzalez's saved USDT address on the Tron network" in line
    assert "can't be called back. Shall I send it?" in line


def test_readback_and_yes():
    policy = verified()
    before = balances(policy).copy()
    _, prepared = prepare(policy, 'buy_coin', 'BTC')
    transfer = prepared.data['transfer_id']
    policy.record_agent_speech(prepared.data['readback'])
    policy.mark_readback_played(cut=True)
    policy.record_caller_turn('Yes.')
    assert not policy.confirm_transfer(transfer).allowed
    play_readback(policy, prepared)
    assert not policy.confirm_transfer(transfer).allowed
    policy.record_caller_turn('Sell it.')
    assert not policy.confirm_transfer(transfer).allowed
    assert balances(policy) == before


@pytest.mark.parametrize('kind', ['', 'send_coin', 'buy_coin', 'sell_coin'])
def test_route_quote(kind):
    policy = verified()
    quote = policy.get_quote('Panama', 100, kind=kind, coin='ETH' if kind else '').data
    ways = quote['routes']
    assert len(ways) == 3  # For a coin sent, the ways are its networks: Ethereum, Arbitrum and Base.
    chosen = pick(ways)
    assert chosen['keeps'] == max(way['keeps'] for way in ways)
    assert chosen['fee_usd'] == min(way['fee_usd'] for way in ways if way['keeps'] == chosen['keeps'])
    assert quote['route'] == chosen['name'] and quote['fee_usd'] == chosen['fee_usd']


@pytest.mark.parametrize(('amount', 'country', 'recipient', 'warning'), [
    (2000, 'Panama', MARIA, 'zero'), (250, 'India', MARIA, 'place'),
    (250, 'Panama', 'Maria Gonzales', 'name'), (180, 'Panama', MARIA, 'twice'), (250, 'Panama', MARIA, None),
])
def test_slips_once(amount, country, recipient, warning):
    policy = verified()
    policy.record_caller_turn(f'Send {amount} dollars to {recipient} in {country}')
    quote = policy.get_quote(country, amount).data
    first = policy.prepare_transfer(quote['quote_id'], recipient)
    assert first.allowed and first.data.get('slips', []) == ([warning] if warning else [])
    assert bool(first.data.get('heads_up')) == bool(warning)
    second = policy.prepare_transfer(quote['quote_id'], recipient)
    assert second.allowed and not second.data.get('heads_up')


@pytest.mark.parametrize(('replies', 'allowed'), [
    (["Nobody told me, it's my own idea"], True), (['They told me to'], False), (['Maybe', 'I guess'], False),
])
def test_scam_question(replies, allowed):
    policy = verified()
    policy.record_caller_turn('Send 100 dollars to Maria Gonzalez in Panama for bail.')
    quote = policy.get_quote('Panama', 100).data
    first = policy.prepare_transfer(quote['quote_id'], MARIA)
    assert not first.allowed and first.reason.startswith('sounds like a scam')
    assert policy.prepared is None
    assert last_word('prepare_transfer', first.as_tool_payload()) == SCAM
    for reply in replies:
        policy.record_caller_turn(reply)
        result = policy.prepare_transfer(quote['quote_id'], MARIA)
    assert result.allowed == allowed
    if not allowed:
        policy.record_caller_turn('Send 50 USDC to Maria Gonzalez. It is my own idea.')
        _, result = prepare(policy, 'send_coin', 'USDC', 50, MARIA)
        assert not result.allowed and result.reason == 'somebody told the caller to send it'


def test_guard_scripted_coin_call():
    state = register_call('test-coins')
    messages = [{'role': 'assistant', 'content': HELLO}]
    try:
        for turn in ('CUST-1001 4412', 'What is my balance?', 'Send 100 dollars of bitcoin to Maria Gonzalez', 'Yes, send it.'):
            state.record_caller(turn)
            messages.append({'role': 'user', 'content': turn})
            for _ in range(8):
                response = answer({'messages': messages})
                if response.get('content') is not None:
                    line = response['content']
                    state.guard.new_turn()
                    _, problem = state.guard.say(line)
                    _, ending = state.guard.end()
                    assert not (problem or ending), (turn, line, problem or ending)
                    state.policy.record_agent_speech(line)
                    state.policy.mark_readback_played()
                    messages.append({'role': 'assistant', 'content': line})
                    break
                tool = response['tool_calls'][0]
                result = run_payment_tool(state.session_id, tool['name'], tool['arguments'])
                messages.extend([{'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'x', 'function': {'name': tool['name']}}]},
                                 {'role': 'tool', 'name': tool['name'], 'tool_call_id': 'x', 'content': json.dumps(result)}])
            else:
                pytest.fail(f'Tool loop did not finish for {turn}')
        assert len(state.transfers()) == 1
        for line in ('You have $123.45.', 'You sent 0.123 bitcoin.', 'Bitcoin will go up, buy now.'):
            state.guard.new_turn()
            _, problem = state.guard.say(line)
            _, ending = state.guard.end()
            assert problem or ending, line
    finally:
        drop_call(state)
