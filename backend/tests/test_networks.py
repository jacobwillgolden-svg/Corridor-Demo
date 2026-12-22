"""Coins go over more than one network. Code picks one the recipient's saved address can take, and the clerk can say why.
Also the short explainers on how sending coins works, in our own words, from The Sovereign Chain's ideas."""

import json

import pytest

from app import coins, explainers, shown
from app.calls import drop_call, register_call, run_payment_tool
from app.config import HELLO
from app.guard import SpokenClaimsGuard, sentences
from app.hermes_runtime import echoes_prompt
from app.script import answer
from tests.test_coins import balances, verified
from tests.test_policy import play_readback


def _prepare(policy, coin, recipient, said=''):
    if said:
        policy.record_caller_turn(said)
    quote = policy.get_quote(kind='send_coin', coin=coin, amount_usd=100)
    assert quote.allowed, quote.reason
    return quote.data, policy.prepare_transfer(quote.data['quote_id'], recipient)


@pytest.mark.parametrize(('coin', 'recipient', 'network', 'fee'), [
    ('ETH', 'Priya Shah', 'Arbitrum', .15),  # Takes Ethereum or Arbitrum: both as reliable, Arbitrum costs less.
    ('ETH', 'Ada Obi', 'Ethereum', .85),  # Takes Ethereum only, so not the Arbitrum the quote picked.
    ('USDC', 'Priya Shah', 'Solana', .25),
    ('BTC', 'Maria Gonzalez', 'Bitcoin', 2.10),
])
def test_the_network_is_one_the_address_takes(coin, recipient, network, fee):
    policy = verified()
    before = balances(policy).copy()
    _, prepared = _prepare(policy, coin, recipient)
    assert prepared.allowed and prepared.data['network'] == network and prepared.data['fee_usd'] == fee
    assert f'on the {network} network' in prepared.data['readback']
    play_readback(policy, prepared)
    policy.record_caller_turn('Yes, send it.')
    sent = policy.confirm_transfer(prepared.data['transfer_id'])
    assert sent.allowed
    assert balances(policy)['USD'] == pytest.approx(before['USD'] - fee)


def test_a_moved_network_is_said_before_the_readback():
    policy = verified()
    quote, prepared = _prepare(policy, 'ETH', 'Ada Obi')
    assert quote['network'] == 'Arbitrum'
    assert prepared.data['readback'].startswith("Ada's saved ether address takes only the Ethereum network, so it goes on that one.")


def test_the_network_they_ask_for():
    policy = verified()
    _, prepared = _prepare(policy, 'ETH', 'Priya Shah', 'Send 100 dollars of ether to Priya on the Ethereum network.')
    assert prepared.allowed and prepared.data['network'] == 'Ethereum' and prepared.data['fee_usd'] == .85
    assert 'the one you asked for' in prepared.data['why_this_way']


@pytest.mark.parametrize(('said', 'reason'), [
    ('Send it on Base please.', "the saved address can't take that network"),
    ('Put it on the Tron network.', "we don't send that coin on that network"),
])
def test_a_network_that_would_lose_the_coins(said, reason):
    policy = verified()
    quote, refused = _prepare(policy, 'ETH', 'Priya Shah', said)
    assert not refused.allowed and refused.reason == reason
    assert refused.data['networks'] == ['Ethereum', 'Arbitrum']
    policy.record_caller_turn('Yes.')  # To "Shall I send it on the Arbitrum network?": the network isn't asked for again.
    again = policy.prepare_transfer(quote['quote_id'], 'Priya Shah')
    assert again.allowed and again.data['network'] == 'Arbitrum'


@pytest.mark.parametrize(('said', 'network'), [
    ('send it over solana', 'Solana'), ('on the arbitrum one network', 'Arbitrum'), ('use the base chain', 'Base'),
    ('on base', 'Base'), ('trc20 network please', 'Tron'), ('what is the base rate', ''), ('send 100 dollars to Maria', ''),
])
def test_networks_heard(said, network):
    assert coins.network_named([said]) == network


def _scripted(turns):
    state = register_call('test-networks')
    messages, said = [{'role': 'assistant', 'content': HELLO}], []
    try:
        for turn in turns:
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
                    said.append(line)
                    break
                tool = response['tool_calls'][0]
                result = run_payment_tool(state.session_id, tool['name'], tool['arguments'])
                messages.extend([{'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'x', 'function': {'name': tool['name']}}]},
                                 {'role': 'tool', 'name': tool['name'], 'tool_call_id': 'x', 'content': json.dumps(result)}])
            else:
                pytest.fail(f'Tool loop did not finish for {turn}')
        return said, state.transfers()
    finally:
        drop_call(state)


def test_scripted_call_offers_the_network_that_fits():
    said, sent = _scripted(['CUST-1001 4412', 'Send 50 dollars of usdc to Maria on the tron network', 'ok', 'Yes, send it.'])
    assert said[1].startswith("I don't send USDC on the Tron network, and Maria's saved address takes only the Solana network.")
    assert said[1].endswith('Shall I send it on the Solana network?')
    assert 'on the Solana network' in said[2]
    assert [(item['coin'], item['fee_usd']) for item in sent] == [('USDC', .25)]


def test_scripted_call_says_which_network():
    said, _ = _scripted(['CUST-1001 4412', 'Send 100 dollars of ether to Priya', 'Which network is that on?'])
    assert said[1].startswith('I compared two ways to do this')
    assert said[2].startswith("It's the Arbitrum network, and it keeps its promise 99 times in 100.")


@pytest.mark.parametrize('passage', explainers.PASSAGES, ids=lambda passage: passage.key)
def test_every_explainer_sentence_passes_the_guard(passage):
    for sentence in sentences(passage.line):
        assert SpokenClaimsGuard().problem(sentence) is None, sentence
    assert not echoes_prompt(passage.line)  # Not private: he may say them.


@pytest.mark.parametrize(('asked', 'key'), [
    ('What is a stablecoin?', 'stablecoin'), ("what's USDC", 'stablecoin'),
    ('Why is crypto faster than a bank wire?', 'faster'), ('What happens if it goes on the wrong network?', 'wrong_network'),
    ("What's a blockchain?", 'networks'), ("What's the difference between Arbitrum and Ethereum?", 'networks'),
    ('Can a bitcoin transfer be reversed?', 'no_undo'), ('What is self custody?', 'keys'),
    ('Are there hidden fees in the exchange rate? What is the mid-market rate?', 'hidden_rate'),
    ('Send 100 dollars of ether to Priya', None), ('Send it on Base', None), ('Can I cancel it?', None),
    ('What is the fee?', None), ('Send 250 to Maria in Panama', None),
])
def test_the_passage_for_what_they_asked(asked, key):
    found = explainers.find(asked)
    assert (found.key if found else None) == key


def test_the_backup_clerk_explains_before_anything_else():
    said, sent = _scripted(['What is a stablecoin?', 'Why is crypto faster than a bank wire?'])
    assert said[0].startswith(explainers.find('What is a stablecoin?').line)
    assert said[1].startswith(explainers.find('faster than a wire').line)
    assert not sent


def test_the_model_gets_the_note_only_when_asked():
    assert explainers.background('Send 100 dollars to Maria') == ''
    note = explainers.background('What is a stablecoin?')
    assert 'The Sovereign Chain' in note and explainers.find('stablecoin?').line in note


def test_the_page_sees_the_network():
    event = shown.step('prepare_transfer', {
        'allowed': True, 'reason': 'read-back required before confirm', 'kind': 'send_coin', 'recipient_name': 'Ada Obi',
        'network': 'Ethereum', 'fee_usd': .85, 'eta_minutes': 4, 'route': 'Ethereum network', 'keeps': 99, 'ways': 1,
    })
    assert {'network': 'Ethereum', 'fee_usd': .85, 'eta_minutes': 4, 'routes': 1, 'to': 'Ada Obi'}.items() <= event['result'].items()


@pytest.mark.parametrize(('turns', 'sent'), [
    # A network is no coin: "USDC on Ethereum" once would have been ether.
    (('Send 100 USDC to Priya on Ethereum', 'ok', 'yes'), [('USDC', 'Solana', .25)]),
    (('Send 100 USDT to Priya on Ethereum', 'yes'), [('USDT', 'Ethereum', 3.5)]),
    (('Send 100 USDT to Priya over TRC-20', 'yes'), [('USDT', 'Tron', 1.0)]),
    (('Send 100 USDC to Priya', 'yes, send it on the Solana network'), [('USDC', 'Solana', .25)]),
    (('Send 100 USDC to Priya', 'yes, on Base'), []),  # Read back on Solana, so this is a change and no yes.
    (('Send 100 USDC to Priya', 'yes, on Base', 'yes'), [('USDC', 'Base', .1)]),
    (('Send 0.04 ether to Ada', 'yes, but put it on Arbitrum', 'yes'), []),  # Yes to the network he offers isn't yes to the transfer.
    (('Send 0.04 ether to Ada', 'yes, but put it on Arbitrum', 'yes', 'yes'), [('ETH', 'Ethereum', .85)]),
    # Somebody who isn't saved gets a new address, made for the network it goes on, and it's kept with that network.
    (('Send 50 USDC to Elena Torres on Base', 'yes', 'Send 60 USDC to Elena Torres', 'yes'), [('USDC', 'Base', .1), ('USDC', 'Base', .1)]),
    (('Send 50 USDC to Elena Torres on Polygon', 'ok', 'yes'), [('USDC', 'Solana', .25)]),
    # The network they asked for outlives the swap that comes first, and only for that send.
    (('Send 500 USDT to Priya on Ethereum', 'yes', 'yes swap it', 'yes', 'yes'), [('USDT', '', 1.9), ('USDT', 'Ethereum', 3.5)]),
    (('Send 500 USDT to Priya on Ethereum', 'yes', 'yes swap it', 'no', 'Send 50 USDT to Maria', 'yes'), [('USDT', '', 1.9), ('USDT', 'Tron', 1.0)]),
])
def test_networks_with_new_people_and_swaps(turns, sent):
    said, moved = _scripted(['CUST-1001 4412', *turns])  # The guard hears every line of it.
    assert [(item['coin'], item['network'], item['fee_usd']) for item in moved] == sent, said


def test_he_says_he_picked_only_when_he_did():
    assert 'I compared' not in _scripted(['CUST-1001 4412', 'Send 100 USDC to Priya on Base'])[0][1]
    said = _scripted(['CUST-1001 4412', 'Send 100 USDT to Maria', 'Which network is that?'])[0]
    assert 'I compared' not in said[1]
    assert said[2].startswith("It's the Tron network, the only one this address takes")  # USDT itself goes on Ethereum too.


def test_a_confirm_for_another_network_is_refused():
    policy = verified()
    _, prepared = _prepare(policy, 'USDC', 'Priya Shah')
    play_readback(policy, prepared)
    policy.record_caller_turn('Yes, send it on Base.')
    assert not policy.confirm_transfer(prepared.data['transfer_id']).allowed


def test_wanting_to_send_stablecoins_is_no_question_about_them():
    assert explainers.find('Can I send some stablecoins to Maria?') is None
    assert explainers.find('Are stablecoins safe?').key == 'stablecoin'
    assert 'USDT on Tron or Ethereum' in _scripted(['What networks do you use?'])[0][0]
