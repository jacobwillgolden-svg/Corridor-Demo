"""What the clerk without a model says about coins. `script.py` runs the call, and comes here when coins are what it's about."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from app import coins, explainers, funding, hearing, routes
from app.coins import BUY, SELL, SEND, SWAP
from app.policy import NEW_AMOUNT

if TYPE_CHECKING:
    from app.script import Desk

COINS_DO = "I can send bitcoin, ether, USDT or USDC to somebody you name, or swap them for dollars."
ASK_WHAT = "Would you like to send it, buy it, or sell it?"
ASK_WHAT_AGAIN = "Shall I send it to somebody, buy it, or sell it?"
ASK_COIN = "Which coin: bitcoin, ether, USDT or USDC?"
ASK_COIN_AGAIN = "Is that bitcoin, ether, USDT or USDC?"
ASK_HOW_MUCH = "How much? Dollars or coins, either works."
ASK_HOW_MUCH_AGAIN = "What amount shall I put down? Dollars or coins, either works."
ASK_CONTACT = "Who is it for? Their name is enough."
ASK_CONTACT_AGAIN = "What's the name of the person it's for?"
OTHER_COIN = "I only handle bitcoin, ether, USDT and USDC."
ASK_SWAP = "Which way: dollars into a coin, or a coin into dollars?"
DOLLARS_ONLY = "I work in US dollars."
IN_DOLLARS = "This one is in dollars."
NO_ADDRESSES = "Nobody has to read me an address. I go by the name, and use the saved address or make a new one."
NO_PICKS = "I can't tell you what to buy or when."
YOURS_TO_PICK = "That one's yours to pick."
NEVER_TELL = "Never tell anybody that, me included. Nobody at a payments desk needs it."
SMALLEST = "The smallest amount is $10."
NETWORKS = f"{explainers._networks_line()} I pick one their address takes, the most reliable of those."
NOT_UNTIL = "I can tell you that once I know who you are."
NO_CONTACTS = "There are no saved contacts on this account yet. Give me a name, and I'll make a new address."
MY_PRICES = "The price comes with the quote."
THE_FEE = "It depends on the coin and the amount, and the quote has it before you say yes."
HOW = re.compile(r"\bhow (?:does|do|would|can|will) [^.?!]*\b(?:work|swap|buy|sell|send)\b", re.IGNORECASE)
# "Can you send bitcoin?" asks what this desk does. "Do I have enough?" asks about an account, and a yes would answer it.
CAN_YOU = re.compile(
    r"^\W*(?:can|could|do|does|may|is it possible to) (?:you|i|we|one|this desk|people)?\b(?![^?]*(?:\b(?:my|mine|enough|have|got|left|limits?|account|hold|balance|more|over|above|under|than|everything|all|half|afford|allowed|okay|ok|wrong|right|saved|address|bank|it|that|this|"
    r"[A-Z][a-z]+'s)\b|\d))[^?]*\b(?:send|sell|buy|swap|do|handle|take|trade|bitcoins?|btc|ether|ethereum|eth|usd[tc]|tether|stablecoins?|crypto|coins?)\b[^?]*\?", re.IGNORECASE
)
_SELLS_SO_MUCH = re.compile(r"\b(?:make|(?<!and )change|instead|more(?! (?:in|on|to))|sell|swap)\b|(?:\d|dollars'?|bucks) (?:worth|of)\b", re.IGNORECASE)
_NO_AMOUNT = re.compile(r"\b(?:leav\w+|left|already|turn(?:s|ed|ing)|by \d)", re.IGNORECASE)  # "That leaves me 1,250." "He turned 30."
_OTHER_MONEY = re.compile(r"\b(?:euros?|pounds|pesos?|naira|rupees?|balboas?|shekels?|yen|francs?|yuan)\b", re.IGNORECASE)
QUESTIONS = (ASK_WHAT, ASK_SWAP, ASK_COIN, ASK_HOW_MUCH, ASK_CONTACT)
AGAIN = {ASK_WHAT: ASK_WHAT_AGAIN, ASK_COIN: ASK_COIN_AGAIN, ASK_HOW_MUCH: ASK_HOW_MUCH_AGAIN, ASK_CONTACT: ASK_CONTACT_AGAIN}


def hear(desk: Desk, text: str) -> None:
    """Take what this turn says about the coins: what to do, which, how much, and for whom."""
    text = coins.without_the_network(text, desk.last_line) if desk.coin else text
    text = text if desk.action == SELL else hearing.LESS_THE_FEE.sub(" ", text)  # It's on top, and he reads it out again.
    text = coins.off_network(text, bool(desk.coin))  # The policy hears which network. Here it would be a coin, or a name.
    if desk.asked == ASK_SWAP and not coins.read(text).action:
        if re.search(r"\b(?:first|former)\b", text, re.IGNORECASE):
            text = "swap dollars into a coin"
        elif re.search(r"\b(?:second|other|latter)\b", text, re.IGNORECASE):
            text = "swap a coin into dollars"
        else:
            text = f"swap {text}"
    if desk.asked == ASK_COIN and not coins.which(text) and (nth := re.fullmatch(r"\W*(?:the )?(first|second|third|fourth|last)(?: one| of (?:them|those))?(?:,? please)?\W*", text, re.IGNORECASE)):
        text = coins.NAMES[("BTC", "ETH", "USDT", "USDC")[{"first": 0, "second": 1, "third": 2}.get(nth[1].lower(), 3)]]  # As he named them.
    if coins.extract_numbers(hearing.without_other_money(text)):
        text = hearing.without_other_money(text)  # "Send 200 USDC, that should be about 16,000 rupees."
    exact = hearing.only_exact(text, desk.said)
    if exact != text and not coins.extract_numbers(exact):
        desk.amount = desk.coin_amount = desk.from_amount = None
        desk.rough, desk.share, text = True, 0.0, exact
    if desk.action == SWAP and _still_swapping(desk, text):
        return
    asked_amount = desk.asked in {ASK_HOW_MUCH, "send less?", "swap less?"} or "How much" in desk.last_line or desk.declined  # "What should I change?" "200."
    asked_amount = asked_amount or desk.last_line.endswith(funding.SET_THAT_UP)  # "Or a smaller amount", he had said.
    said = _amounts(desk, text, asked_amount)
    if desk.quote and desk.says_yes() or desk.coin_on and (not asked_amount and _says_it_back(desk, said, text) or _more_or_less(desk, text)):
        return
    if desk.coin_on and not desk.prepared and hearing.ANOTHER_AMOUNT.search(text) and "?" not in text and said.amount is None and said.usd is None:
        desk.amount = desk.coin_amount = desk.from_amount = None  # "A different amount." He asks which.
        desk.share = 0.0
        return
    first = not desk.coin_on
    if first:
        meant = said.action == SEND or not said.action and bool(desk.name)  # Only a send has somebody to go to.
        carried = (desk.amount, desk.name, SEND) if meant else (None, "", "")  # "Pay her in USDC instead."
        desk._clear()
        desk.amount, desk.name, desk.action = carried
        desk.coin_on = True
    if coins.ADDRESS.search(text):
        desk.coin_note = NO_ADDRESSES
    if said.two_coins:
        desk.action, desk.from_coin = SWAP, said.give or said.coins[0]
        desk.coin = next(coin for coin in said.coins if coin != desk.from_coin)
        desk.name = ""
        _swap_amount(desk, text, said)
        return
    if said.action:
        desk.from_coin, desk.from_amount = "", None
    if desk.coin and not said.other and _OTHER_MONEY.search(text) and coins.extract_numbers(text):
        desk.coin_note, desk.bad_amount, said.usd, said.amount = DOLLARS_ONLY, False, None, None  # "500 euros", worth of bitcoin.
    elif not said.coins and (said.other or _OTHER_MONEY.search(text)):
        desk.coin_note = OTHER_COIN
        desk.coin = ""
        desk.coin_amount = None
    elif _OTHER_MONEY.search(text):
        desk.coin_note, said.usd, said.amount = DOLLARS_ONLY, None, None
    unwanted = coins.which(" ".join(re.findall(r"\b(?:not|instead of|rather than) (?:the |my )?\w+", text, re.IGNORECASE)))
    named = [coin for coin in said.coins if coin not in unwanted]
    if named and named[-1] != desk.coin:
        if desk.coin and desk.coin_amount is not None and said.amount is None and said.usd is None and not {desk.coin, named[-1]} <= coins.DOLLAR_COINS:
            desk.coin_amount = None  # It was an amount of the other coin.
        desk.coin = named[-1]
    if said.action and (not desk.action or said.coins or re.search(r"\b(?:want|like|need|meant) to send\b", text, re.IGNORECASE) or said.usd is not None or said.amount is not None or said.action != SEND):
        if desk.action == SEND and said.action != SEND:
            desk.name = ""
        desk.action = said.action
    if not desk.action and desk.coin and desk.amount is not None and re.search(r"\bswap\b", text, re.IGNORECASE):
        desk.action = BUY
    if said.usd is not None and said.usd < coins.LEAST_COIN_USD and desk.coin in ("BTC", "ETH") and not coins.DOLLARS.search(text):
        said.amount, said.usd = said.usd, None  # "1", of ether.
    if said.amount is not None:
        desk.coin_amount, desk.amount, desk.from_amount, desk.share = said.amount, None, None, 0.0
    elif said.usd is not None:
        desk.coin_amount, desk.amount, desk.share = None, said.usd, 0.0
    elif (times := hearing.by_what(text)) and desk.coin and any((desk.quote.get("kind"), desk.amount, desk.coin_amount, *desk.over)):
        usd, amount = desk.amount or desk.over[0], desk.coin_amount or desk.over[1]
        if amount is not None:  # Of the amount they are talking about, and not of all they own.
            desk.coin_amount, desk.amount, desk.share = coins.rounded(desk.coin, amount * times), None, 0.0
        elif usd is not None:
            desk.coin_amount, desk.amount, desk.share = None, round(usd * times, 2), 0.0
    elif said.share:
        desk.coin_amount, desk.amount, desk.share = None, None, said.share
    if desk.amount == 0 or desk.coin_amount == 0 or re.search(r"(?<![\w-])-\s?\$?\d|\b(?:minus|negative) ", text):
        desk.amount, desk.coin_amount, desk.bad_amount = None, None, True
    if desk.action in ("", SEND):
        _for_whom(desk, text, said)
        if not desk.action and desk.coin and desk.name and (" " in desk.name or coins.contact(desk.name, desk.contacts) or re.search(rf"\b(?:to|for) {re.escape(desk.name.split()[0])}\b", text, re.IGNORECASE)):
            desk.action = SEND  # "Maria, fifty USDC." "Two bitcoin to Maria."


def _amounts(desk: Desk, text: str, asked: bool) -> coins.Said:
    """What the line says about the coins. Once he has read a deal out, a short line with a number in it is another amount: "Okay, 200." """
    said = coins.read(text, at_work=bool(desk.action), bare=asked)
    if desk.prepared and not asked and said.usd is None and said.amount is None and not said.share and "?" not in text and len(text.split()) < 6 and not _NO_AMOUNT.search(text):
        alone = coins.read(text, at_work=True, bare=True)
        said = alone if (alone.usd or 0) >= coins.LEAST_COIN_USD else said
    if said.usd is None or asked:
        return said
    fee, total = (desk.quote["fee_usd"], round(desk.quote["amount_usd"] + desk.quote["fee_usd"], 2)) if desk.quote else (None, None)
    small = fee is not None and fee < coins.LEAST_COIN_USD and (fee % 1 or coins.DOLLARS.search(text))  # Of 2,000 dollars it's 10, and "10 dollars" is an amount.
    the_fee = said.usd == fee and (small or re.search(r"\bfee\b", text, re.IGNORECASE))
    the_total = said.usd == total and (total % 1 or re.search(r"\$|\b(?:dollars?|bucks|total|altogether|in all)\b", text, re.IGNORECASE))  # "Okay, 201." is an amount.
    if (the_fee or the_total) and not NEW_AMOUNT.search(text) or f"{said.usd:g}" in (desk.customer, desk.phone):
        said.usd = None  # "25 cents is fine." "So 251.25 altogether." "4412, as I said."
    return said


def _says_it_back(desk: Desk, said: coins.Said, text: str) -> bool:
    """"So 995 dollars?" "1,000 less the fee." "You take five off?" That's the sale he has read out, and no other amount to sell."""
    quote = desk.quote
    if (desk.action, quote.get("kind"), quote.get("coin")) != (SELL, SELL, desk.coin) or _SELLS_SO_MUCH.search(text):
        return False
    if said.action not in ("", SELL) or said.other or set(said.coins) - {desk.coin}:
        return False
    if said.amount is not None and said.amount != quote["coin_amount"]:
        return False  # "I meant 0.02 bitcoin."
    if said.usd and said.usd < coins.LEAST_COIN_USD and desk.coin in ("BTC", "ETH") and "?" not in text and not coins.DOLLARS.search(text):
        return False  # "Not 0.1, 1." That's one ether, and not the fee of $1.25 without its cents.
    figures = (quote["coin_amount"], *coins.sale_figures(quote["amount_usd"], quote["fee_usd"]))
    numbers = coins.extract_numbers(text)
    return all(number in figures for number in numbers) if numbers else bool(hearing.LESS_THE_FEE.search(text))


def _more_or_less(desk: Desk, text: str) -> bool:
    """"Add 0.1", to one ether, or "50 dollars more"."""
    by = hearing.by_how_much(" ".join(coins.COIN.sub(" ", text).split()))
    usd = desk.amount if desk.amount is not None else desk.quote.get("amount_usd")
    in_dollars = desk.coin_amount is None or bool(coins.DOLLARS.search(text)) or desk.coin in ("BTC", "ETH") and abs(by) >= coins.LEAST_COIN_USD  # Nobody has a hundred bitcoin more.
    if not by or desk.action not in (SEND, BUY, SELL):
        return False
    if in_dollars and usd is None:
        desk.amount = desk.coin_amount = None  # Of a coin that he hasn't priced yet, so he asks how much.
        return True
    changed = round(usd + by, 2) if in_dollars else coins.rounded(desk.coin, desk.coin_amount + by)
    desk.bad_amount = changed <= 0
    changed = None if desk.bad_amount else changed
    desk.amount, desk.coin_amount, desk.share = (changed, None, 0.0) if in_dollars else (None, changed, 0.0)
    return True


def _swap_amount(desk: Desk, text: str, said: coins.Said) -> None:
    """One coin for another: the amount may be of either, or in dollars."""
    amounts = {coin: amount for coin, amount, _, _ in coins.counted(coins.plain(text))}
    if not amounts and said.usd is None and not said.share and (numbers := coins.extract_numbers(hearing.without_asides(said.rest))):  # "From USDC to bitcoin, 200."
        coin = desk.from_coin if numbers[-1] < 1 or desk.from_coin in coins.DOLLAR_COINS else ""
        amounts, said.usd = {coin: numbers[-1]} if coin else {}, None if coin else numbers[-1]
    desk.amount, desk.share = None if amounts else said.usd, said.share
    desk.from_amount, desk.coin_amount = amounts.get(desk.from_coin), amounts.get(desk.coin)


def _still_swapping(desk: Desk, text: str) -> bool:
    """"Make it 0.02", while one coin is being swapped for another."""
    if (times := hearing.by_what(text)) and any((desk.amount, desk.coin_amount, desk.from_amount)):
        desk.amount = round(desk.amount * times, 2) if desk.amount else None
        desk.from_amount = coins.rounded(desk.from_coin, desk.from_amount * times) if desk.from_amount else None
        desk.coin_amount = coins.rounded(desk.coin, desk.coin_amount * times) if desk.coin_amount else None
        return True
    if desk.quote and (by := hearing.by_how_much(" ".join(coins.COIN.sub(" ", text).split()))):  # "Add 50", to 250 USDC for ether.
        in_coins = not coins.DOLLARS.search(text) and (desk.from_coin in coins.DOLLAR_COINS or abs(by) < 1)
        if (changed := desk.quote["from_amount" if in_coins else "amount_usd"] + by) > 0:
            desk.amount, desk.from_amount = (None, coins.rounded(desk.from_coin, changed)) if in_coins else (round(changed, 2), None)
            desk.coin_amount, desk.share = None, 0.0
        return True
    said = _amounts(desk, text, desk.asked == ASK_HOW_MUCH or desk.declined)
    if "?" in text and not (said.coins or said.two_coins or said.amount or said.usd or said.share):
        return True  # "Which countries do you send to?"
    if said.two_coins or said.action not in ("", SWAP) and (said.coins or said.action == SEND) or not set(said.coins) <= {desk.from_coin, desk.coin}:
        return False
    if said.coins or said.usd is not None or said.share or said.amount is not None:
        if said.amount is not None and not said.coins:
            desk.amount, desk.coin_amount, desk.from_amount = None, None, said.amount
        elif said.amount is not None or said.usd is not None or said.share:
            _swap_amount(desk, text, said)
    return True


_GETS_THEM = re.compile(r"\b([A-ZÀ-Þ][\w'’.-]*(?:\s+[A-ZÀ-Þ][\w'’.-]*)+) (?i:needs?|wants?|gets?|should (?:get|have)|is (?:waiting|asking) for|asked (?:me |us )?for)\b")  # "Can Maria Gonzalez get 60 USDC from me?"


def _for_whom(desk: Desk, text: str, said: coins.Said) -> None:
    words = coins.COIN.sub(" ", coins.ADDRESS.sub(" ", said.rest or coins.plain(text)))
    unwanted = re.sub(r"\b(?:not|instead of|rather than) (?:to |for )?\w+", " ", words, flags=re.IGNORECASE)
    found = []
    for person in desk.contacts:
        match = re.search(rf"\b{re.escape(person['name'].split()[0])}\b(?:\s+[^\W\d_]+)?", unwanted, re.IGNORECASE)
        known = coins.contact(match.group(0), desk.contacts) if match else None
        if match and (known or not re.match(r"[A-Z]", match.group(0).split()[-1])):
            found.append((match.start(), person["name"]))
    if found:
        found.sort()
        mended = re.search(r"\b(?:no|not|actually|instead|sorry|wait|meant)\b", text, re.IGNORECASE)
        desk.two = len(found) > 1 and not mended  # He does the first, and says so.
        desk.name = found[-1 if mended else 0][1]
        return
    before = desk.name
    desk.name = ""
    from app.script import ASK_NAME, ANOTHER_NAME

    asked, desk.asked = desk.asked, ASK_NAME if desk.asked == ASK_CONTACT or before and ANOTHER_NAME.search(text) else desk.asked
    desk._to_whom(" ".join(unwanted.split()))
    desk.asked = asked
    if not desk.name and (gets := _GETS_THEM.search(text)):
        desk.name = gets[1]
    name = re.sub(r"['’]s\b", "", desk.name)
    known = coins.contact(name, desk.contacts) if name else None
    desk.name = known["name"] if known else name or before


def fits(desk: Desk) -> bool:
    quote = desk.quote
    if not quote or (quote.get("kind"), quote.get("coin"), quote.get("from_coin", "")) != (desk.action, desk.coin, desk.from_coin):
        return False
    if desk.from_amount is not None:
        return quote["from_amount"] == coins.rounded(desk.from_coin, desk.from_amount)
    if desk.coin_amount is not None:
        return quote["coin_amount"] == coins.rounded(desk.coin, desk.coin_amount)
    return desk.amount is not None and quote["amount_usd"] == round(desk.amount, 2)


def says_yes(desk: Desk) -> bool:
    from app.policy import clear_yes

    quote = desk.quote
    give = (quote["from_coin"], quote["from_amount"]) if quote.get("from_coin") else None
    turn = coins.yes_words(coins.yes_on(desk.said, quote.get("network", "")), quote["kind"], quote["coin"], quote["coin_amount"], give)
    amounts = coins.yes_amounts(desk.said, quote["kind"], quote["amount_usd"], quote["fee_usd"])
    return any(clear_yes(turn, usd, quote["fee_usd"], desk.name if quote["kind"] == SEND else "", "") for usd in amounts)


def quote_line(quote: dict[str, Any]) -> str:
    coin, usd, fee = coins.named(quote["coin"], quote["coin_amount"]), coins.dollars(quote["amount_usd"]), f"${quote['fee_usd']:,.2f}"
    if quote["kind"] == SEND:
        net = quote.get("network")
        if quote["coin"] in coins.DOLLAR_COINS:
            lead = f"To send {coin} on the {net} network, the fee is {fee}" if net else f"To send {coin}, the network fee is {fee}"
        else:
            lead = f"{coin} is worth {usd} here. " + (f"On the {net} network, the fee is {fee}" if net else f"The network fee is {fee}")
        return f"{lead}, and it takes about {quote['eta_minutes']} minutes."
    if quote["kind"] == BUY:
        return f"{usd} buys {coin}, and the fee is {fee}."
    if quote["kind"] == SWAP:
        return f"{coins.named(quote['from_coin'], quote['from_amount'])} swaps for {coin}, and the fee is {fee}."
    return f"{coin} sells for {usd}, less a fee of {fee}, so you get {coins.dollars(quote['receive_amount'])}."


def about_the_quote(desk: Desk) -> str:
    quote, text, facts = desk.quote, desk.said, []
    if re.search(r"\b(?:fees?|costs?|charges?)\b", text, re.IGNORECASE):
        facts.append(f"The fee is ${quote['fee_usd']:,.2f}.")
    if re.search(r"\b(?:when|how long|how fast|arrives?|minutes|today|take)\b", text, re.IGNORECASE):
        facts.append(f"It takes about {quote['eta_minutes']} minutes." if quote["kind"] == SEND else "It's done as soon as you say yes.")
    if coins.PRICE.search(text):
        facts.append(coins.price_line((coins.which(text) or [quote["coin"]])[0]))
    return " ".join(facts) or quote_line(quote)


def aside(desk: Desk) -> str:
    """The answer to a question about coins, or nothing."""
    text = desk.said
    if coins.PHRASE.search(text):
        return NEVER_TELL
    advice = coins.ADVICE.search(text) and (desk.coin_on or coins.talk(text) or coins.which(desk.last_line))
    if not (desk.coin_on or advice or coins.talk(text) or coins.BALANCE.search(text) or coins.CONTACTS.search(text)):
        return ""
    named = coins.which(text) or ([desk.coin] if desk.coin else []) or coins.which(desk.last_line)[:1]
    if advice:
        return f"{NO_PICKS} {coins.price_line(named[0]) if named else MY_PRICES}"
    if coins.BALANCE.search(text):
        if not desk.verified or not desk.balances:
            return NOT_UNTIL if not desk.verified else ""
        only = coins.which(text)
        worth = coins.price_line(only[0]) if len(only) == 1 and coins.PRICE.search(text) and "worth" in text.lower() else ""
        return f"{coins.balance_line(desk.balances, only[0] if len(only) == 1 else '')} {worth}".strip()
    if re.search(r"\bwhy\b", text, re.IGNORECASE) and re.search(r"\b(?:saved|contacts?|address)\b", text, re.IGNORECASE):
        return NO_ADDRESSES
    if coins.CONTACTS.search(text):
        return contacts_line(desk, *coins.which(text)[:1]) if desk.verified else NOT_UNTIL
    passage = explainers.find(text)
    if coins.NETWORK.search(text) and not (passage and passage.key != "networks"):
        if desk.quote.get("kind") == SEND and desk.quote.get("why_this_way"):
            return str(desk.quote["why_this_way"])
        return NETWORKS
    if passage:
        return passage.line
    if re.search(r"\bfees?\b|\bcosts?\b|\bcharge\b", text, re.IGNORECASE) and not desk.quote:
        return THE_FEE
    if desk.quote.get("kind") and re.search(r"\b(?:fees?|costs?|charges?|rate|price|when|how long|minutes)\b", text, re.IGNORECASE):
        return about_the_quote(desk)
    if coins.PRICE.search(text) and named:
        return coins.price_line(named[0])
    if desk.quote and not desk.quote.get("kind") and coins.talk(text) and "?" in text:
        return IN_DOLLARS
    if coins.read(text).other and not coins.which(text):
        return OTHER_COIN
    return ""


def contacts_line(desk: Desk, coin: str = "") -> str:
    names = coins.saved_for(coin, desk.contacts) if coin else [person["name"] for person in desk.contacts]
    if not names:
        return NO_CONTACTS if not desk.contacts else f"None of your contacts has a saved {coins.NAMES[coin]} address."
    what = f" with {'an' if coin == 'ETH' else 'a'} {coins.NAMES[coin]} address" if coin else ""
    return f"Your saved contact{what} is {names[0]}." if len(names) == 1 else f"Your saved contacts{what} are {coins.list_of(names)}."


def missing(desk: Desk) -> tuple[str, str]:
    """What he still has to ask, and what he says before it."""
    if desk.coin_note == NO_ADDRESSES and not desk.name:
        return NO_ADDRESSES, ASK_CONTACT if desk.verified else ""
    if not desk.action:
        return desk.coin_note, ASK_WHAT if desk.coin else ASK_SWAP if re.search(r"\bswap", desk.said, re.IGNORECASE) else f"{COINS_DO} {ASK_COIN}"
    if not desk.coin:
        picks = re.search(r"\b(?:any(?: of them| one)?|whatever|whichever|you (?:choose|pick|decide)|(?:doesn't|don't) (?:matter|care|mind)|(?:the |is )?(?:best|cheapest))\b", desk.said, re.IGNORECASE) and desk.asked == ASK_COIN
        return desk.coin_note or (YOURS_TO_PICK if picks else ""), ASK_COIN
    if desk.bad_amount:
        return "It has to be more than zero.", ASK_HOW_MUCH
    if desk.amount is None and desk.coin_amount is None and desk.from_amount is None and not desk.share:
        most = desk.verified and desk.balances and re.search(r"\bas much as i can\b|\bcan i afford\b", desk.said, re.IGNORECASE)
        return desk.coin_note or desk.why_no_amount() or (coins.balance_line(desk.balances, "USD" if desk.action == BUY else desk.from_coin or desk.coin) if most else ""), ASK_HOW_MUCH
    return "", ""


def quote_arguments(desk: Desk) -> dict[str, Any]:
    how_much = {"coin_amount": desk.coin_amount} if desk.coin_amount is not None else {"amount_usd": desk.amount}
    if desk.from_amount is not None:
        how_much = {"from_amount": desk.from_amount}
    return {"kind": desk.action, "coin": desk.coin, **({"from_coin": desk.from_coin} if desk.from_coin else {}), **how_much}


def what_for(desk: Desk) -> str:
    """"2 bitcoin to Maria", "buying 100 dollars of bitcoin", "selling 3 bitcoin", "swapping 2 ether for bitcoin"."""
    if not desk.coin or not desk.action:
        return ""
    coin, gives = coins.NAMES[desk.coin], coins.NAMES.get(desk.from_coin, "")
    dollars = f"{desk.amount:,.2f}".removesuffix(".00") + " dollars" if desk.amount is not None else ""
    if desk.action == SWAP:
        out = coins.named(desk.from_coin, desk.from_amount) if desk.from_amount is not None else f"{dollars} of {gives}" if dollars else gives
        return f"swapping {out} for {coins.named(desk.coin, desk.coin_amount) if desk.coin_amount is not None else coin}"
    much = coins.named(desk.coin, desk.coin_amount) if desk.coin_amount is not None else f"{dollars} of {coin}" if dollars else coin
    if desk.action == SEND:
        return f"{much} to {desk.name}" if desk.name else much
    return f"{'buying' if desk.action == BUY else 'selling'} {much}"


def next_step(desk: Desk, before: str, asks_id: str) -> dict[str, Any]:
    """Do the next step with the coins, or ask for the one thing that's missing."""
    from app.script import _whose_name, say, use

    first, ask = missing(desk)
    if not desk.coin and desk.verified and desk.amount is not None and desk.fine != desk.amount:
        return use("get_quote", kind=desk.action or SEND, coin="", amount_usd=desk.amount)
    if ask or first:
        told = before or (aside(desk) if "?" in desk.said or coins.BALANCE.search(desk.said) else "")
        if not told and "?" in desk.said and not ask.startswith(COINS_DO) and not first:
            told = "Yes." if CAN_YOU.search(desk.said) else ""
        return say(told, first if first not in told else "", ask)
    if desk.share:  # "All my bitcoin" is an amount only once he knows what there is.
        if not desk.verified:
            return say(before, "I'll need to know who you are first.", asks_id)
        gives = desk.from_coin or desk.coin
        held = desk.balances.get("USD" if desk.action == BUY else gives, 0.0) * desk.share
        desk.amount, desk.coin_amount = (round(held, 2), None) if desk.action == BUY else (None, None if desk.from_coin else coins.rounded(desk.coin, held))
        desk.from_amount = coins.rounded(gives, held) if desk.from_coin else None
        desk.share = 0.0
        if not held:
            desk.coin_amount = desk.from_amount = None
            return say(before, coins.balance_line(desk.balances, gives), "What would you like to do?")
    if not fits(desk):
        return use("get_quote", **quote_arguments(desk))
    asking = "?" in desk.said or bool(re.search(r"\b(?:fees?|how long|when)\b", desk.said, re.IGNORECASE))
    before = " ".join(part for part in (before, desk.coin_note, "" if desk.quoted and not asking else about_the_quote(desk) if desk.quoted else quote_line(desk.quote)) if part)
    if not desk.verified:
        return say(before, asks_id)
    if desk.action == SEND and not desk.name:
        return say(before, _whose_name(desk, ASK_CONTACT))
    return use("prepare_transfer", quote_id=desk.quote.get("quote_id"), **({"recipient_name": desk.name} if desk.action == SEND else {}))


def refused(desk: Desk, result: dict[str, Any]) -> tuple[str, str]:
    """After code said no to a quote, a read-back or a yes: what he says, and what he asks."""
    reason = str(result.get("reason") or "")
    if reason.startswith("under the smallest"):
        return SMALLEST, ASK_HOW_MUCH
    if reason == "not enough in the account":
        short = str(result.get("short_of") or "USD")
        have = coins.balance_line(result.get("balances") or {"USD": 0.0}, short)
        need = "The fee comes out of your dollars." if short == "USD" and desk.action == SEND else ""
        return f"There isn't enough for that. {have} {need}".strip(), ASK_HOW_MUCH
    if reason in ("we don't send that coin on that network", "the saved address can't take that network"):
        return _other_network(desk, result)
    if "coin" in reason:
        return OTHER_COIN, ASK_COIN
    return "I can't do that amount.", ASK_HOW_MUCH


def _other_network(desk: Desk, result: dict[str, Any]) -> tuple[str, str]:
    """They asked for a network the coins can't go on: why not, and the one it can go on instead."""
    coin, asked = str(result.get("coin") or desk.coin), str(result.get("network") or "")
    ours = routes.networks_of(coin)
    takes, spoken = tuple(result.get("networks") or ours), coins.NAMES.get(coin, "coin")
    best = routes.pick([way for way in routes.compare(SEND, 0.0, 0.0, coin) if way["network"] in takes])["network"]
    whose = f"{str(result['saved_contact']).split()[0]}'s saved" if result.get("saved_contact") else ""
    where = f"only the {takes[0]} network" if len(takes) == 1 else f"only {coins.or_list(takes)}"
    if asked in ours:
        said = f"On the {asked} network the coins would be lost, because {whose} {spoken} address takes {where}."
    elif whose:
        said = f"I don't send {spoken} on the {asked} network, and {whose} address takes {where}."
    else:
        said = f"I don't send {spoken} on the {asked} network, {where}."
    return said, f"Shall I send it on the {best} network?"
