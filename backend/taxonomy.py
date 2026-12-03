"""Intent taxonomy mirrored from the dataset (category -> sub-category) plus policy groups
and seed templates used to synthesise classifier training data.

Label = sub-category; the three duplicated "General Enquiry" sub-categories are
disambiguated with their category in parentheses so labels are unique.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IntentDef:
    label: str
    category: str
    sub_category: str
    group: str  # policy-clause id prefix: ORD/RET/REF/CAN/PAY/ACC/FRD/ESC/POL
    seeds: tuple[str, ...]


def _d(label: str, category: str, sub: str, group: str, *seeds: str) -> IntentDef:
    return IntentDef(label, category, sub, group, tuple(seeds))


TAXONOMY: list[IntentDef] = [
    # ---------------- Order Related ----------------
    _d("Order status enquiry", "Order Related", "Order status enquiry", "ORD",
       "where is my order", "what is the status of my order", "when will my {item} be delivered",
       "track my order please", "has my {item} been shipped yet", "mera order kab aayega",
       "order ka status batao", "can you tell me where my package is", "is my parcel out for delivery",
       "expected delivery date for my {item}?", "wheres my order", "status of order {oid}"),
    _d("Delayed", "Order Related", "Delayed", "ORD",
       "my order is late", "delivery is delayed by {days} days", "it was supposed to arrive {days} days ago",
       "why is my {item} delayed", "promised date passed and still no delivery", "order abhi tak nahi aaya, late ho gaya",
       "you missed the delivery date", "my {item} is {days} days late what compensation will i get",
       "delivery date was last week still waiting", "order bahut late hai", "delayed shipment again",
       "my order still hasn't come", "order not received yet", "my {item} has not arrived yet", "still not delivered",
       "it should have been here by now", "parcel hasn't reached me even after the promised date"),
    _d("Unable to track", "Order Related", "Unable to track", "ORD",
       "tracking link is not working", "i cannot track my order", "tracking shows no updates",
       "tracking id invalid", "no tracking information available for my {item}", "tracking page blank hai",
       "the courier website says awb not found", "unable to see tracking details"),
    _d("Customer Requested Modifications", "Order Related", "Customer Requested Modifications", "ORD",
       "i want to change my delivery address", "can i change the size of my order", "update phone number on my order",
       "change delivery slot please", "modify my order before shipping", "address galat daal diya change karna hai",
       "can i add another item to my order", "change the colour of my {item}"),
    _d("Installation/demo", "Order Related", "Installation/demo", "ORD",
       "when will the technician come for installation", "i need installation for my {item}",
       "demo for my washing machine not done", "installation visit not scheduled", "book installation for ac",
       "installation wala kab aayega", "nobody came for the tv installation", "schedule demo for my {item}"),
    _d("Invoice request", "Order Related", "Invoice request", "ORD",
       "i need the invoice for my order", "send me the gst invoice", "invoice not available in app",
       "download bill for my {item}", "please email the tax invoice", "bill chahiye order ka",
       "invoice has wrong name", "how do i get my invoice"),
    _d("Order Verification", "Order Related", "Order Verification", "ORD",
       "is this order genuine", "i received a call to verify my order", "verify my order please",
       "why is my order on hold for verification", "order verification pending", "confirm my order is placed"),
    _d("Priority delivery", "Order Related", "Priority delivery", "ORD",
       "can i get faster delivery", "i need it urgently by tomorrow", "upgrade to express delivery",
       "can you deliver my {item} today", "priority shipping available?", "jaldi deliver kar do please",
       "need same day delivery", "please expedite my order"),
    _d("Seller Cancelled Order", "Order Related", "Seller Cancelled Order", "CAN",
       "seller cancelled my order", "why was my order cancelled without asking", "my order got cancelled by the seller",
       "order cancelled automatically", "seller ne order cancel kar diya", "i did not cancel but it shows cancelled"),
    _d("General Enquiry (Order Related)", "Order Related", "General Enquiry", "ORD",
       "i have a question about my order", "general question regarding an order", "need some info about my order",
       "can you help with my order details", "order ke baare mein query hai", "how many items are in my order"),
    # ---------------- Returns ----------------
    _d("Reverse Pickup Enquiry", "Returns", "Reverse Pickup Enquiry", "RET",
       "when will the pickup happen for my return", "pickup agent did not come", "reverse pickup status",
       "return pickup kab hoga", "pickup has been rescheduled again", "nobody came to collect my return",
       "pickup boy cancelled my return pickup", "what time is my return pickup"),
    _d("Return request", "Returns", "Return request", "RET",
       "i want to return my {item}", "how do i return this product", "return my order please",
       "can i return the {item} i bought", "mujhe ye product return karna hai", "i dont like it want to return",
       "start a return for my order", "is my {item} returnable", "return window for {item}?"),
    _d("Exchange / Replacement", "Returns", "Exchange / Replacement", "RET",
       "i want a replacement", "exchange my {item} for a different size", "replace my defective {item}",
       "can i get an exchange", "replacement chahiye", "size exchange please", "send me a new piece instead"),
    _d("Damaged", "Returns", "Damaged", "RET",
       "my {item} arrived damaged", "the product is broken", "screen cracked on delivery",
       "box was damaged and item broken", "toota hua product aaya", "received a damaged {item}",
       "item came physically damaged", "my {item} is damaged and i am very upset"),
    _d("Missing", "Returns", "Missing", "RET",
       "item missing from my package", "i received an empty box", "one product is missing in the order",
       "package delivered but item not inside", "box khali tha", "accessories missing from the box",
       "order marked delivered but i never got it"),
    _d("Wrong", "Returns", "Wrong", "RET",
       "i received the wrong item", "wrong product delivered", "got a different colour than ordered",
       "this is not what i ordered", "galat product aaya hai", "wrong size sent", "you sent someone elses order"),
    _d("Product related Issues", "Returns", "Product related Issues", "RET",
       "the product is not working", "my {item} stopped working after a day", "quality is very poor",
       "defective product received", "product kaam nahi kar raha", "battery drains too fast in my {item}"),
    _d("Fraudulent User", "Returns", "Fraudulent User", "FRD",
       "someone placed an order from my account", "i got a fake call asking for otp", "unauthorised order on my account",
       "i think my account is hacked", "fraud call from shopzilla number", "kisi ne mere account se order kiya",
       "scam message asking for payment", "someone is pretending to be shopzilla support"),
    _d("Service Centres Related", "Returns", "Service Centres Related", "RET",
       "where is the nearest service centre", "service center address for my {item}", "need service centre details",
       "service centre number please", "brand service center kahan hai", "how to contact the service centre"),
    _d("Service Center - Service Denial", "Returns", "Service Center - Service Denial", "RET",
       "service centre refused to repair", "service center denied warranty service", "they refused service for my {item}",
       "service centre ne mana kar diya", "service center is not accepting my device"),
    _d("Technician Visit", "Returns", "Technician Visit", "RET",
       "technician visit not done", "need a technician to check my {item}", "technician did not come",
       "reschedule technician visit", "technician kab aayega", "book a technician visit"),
    _d("Self-Help", "Returns", "Self-Help", "RET",
       "how do i do this myself in the app", "self help option for returns", "where is the help section",
       "can i solve this without calling", "guide me through the app steps"),
    _d("Return cancellation", "Cancellation", "Return cancellation", "RET",
       "cancel my return request", "i dont want to return anymore", "stop the return pickup",
       "return cancel karna hai", "withdraw my return", "please cancel the return i raised"),
    _d("General Enquiry (Returns)", "Returns", "General Enquiry", "RET",
       "question about the return policy", "general query on returns", "what is your returns process",
       "return policy kya hai", "do you accept returns on sale items"),
    # ---------------- Cancellation ----------------
    _d("Not Needed", "Cancellation", "Not Needed", "CAN",
       "cancel my order", "i dont need this anymore please cancel", "how do i cancel my order",
       "please cancel the {item} i ordered", "order cancel kar do", "i ordered by mistake cancel it",
       "cancel order {oid}", "want to cancel before it ships"),
    # ---------------- Refund Related ----------------
    _d("Refund Enquiry", "Refund Related", "Refund Enquiry", "REF",
       "when will i get my refund", "refund status please", "where is my refund", "refund kab aayega",
       "how long does refund take", "i returned the {item} but no refund yet", "refund not credited",
       "has my refund been processed"),
    _d("Refund Related Issues", "Refund Related", "Refund Related Issues", "REF",
       "i want a refund", "refund my money now", "give me full refund", "refund amount is wrong",
       "i got less refund than i paid", "paisa wapas chahiye", "i demand a refund of rs {amount}",
       "refund was rejected why", "refund me for the {item}"),
    _d("COD Refund Details", "Refund Related", "COD Refund Details", "REF",
       "i paid cash on delivery how will i get refund", "cod refund bank details", "refund for cod order",
       "where do i add bank account for refund", "cash on delivery ka refund kaise milega"),
    # ---------------- Payments ----------------
    _d("Online Payment Issues", "Payments related", "Online Payment Issues", "PAY",
       "payment failed but money debited", "upi payment deducted but order not placed", "card payment failed",
       "paisa kat gaya order nahi hua", "transaction failed amount deducted", "payment declined at checkout"),
    _d("Payment related Queries", "Payments related", "Payment related Queries", "PAY",
       "what payment options do you have", "can i pay with upi", "is cash on delivery available",
       "payment methods kya hai", "can i change payment mode", "do you accept credit cards"),
    _d("Wallet related", "Payments related", "Wallet related", "PAY",
       "wallet balance not showing", "money not added to shopzilla wallet", "how to use wallet balance",
       "wallet se paisa nahi kata", "wallet refund missing"),
    _d("PayLater related", "Payments related", "PayLater related", "PAY",
       "paylater limit issue", "how to repay paylater", "paylater bill wrong", "pay later not working",
       "paylater due date kya hai"),
    _d("Card/EMI", "Payments related", "Card/EMI", "PAY",
       "emi option not available", "convert my purchase to emi", "no cost emi not applied",
       "emi interest charged wrongly", "card emi kaise kare"),
    _d("Billing Related", "Payments related", "Billing Related", "PAY",
       "charged twice for my order", "extra charges on my bill", "billing amount is wrong",
       "double payment ho gaya", "why was i charged delivery fee"),
    _d("Payment pending", "Payments related", "Payment pending", "PAY",
       "payment shows pending", "my payment is stuck in pending", "pending payment status",
       "payment pending dikha raha hai", "transaction still processing"),
    _d("e-Gift Voucher", "Payments related", "e-Gift Voucher", "PAY",
       "gift voucher not working", "how to redeem e gift voucher", "egv code invalid",
       "gift card balance check", "voucher apply nahi ho raha"),
    # ---------------- Offers & Cashback ----------------
    _d("Other Cashback", "Offers & Cashback", "Other Cashback", "PAY",
       "cashback not received", "where is my cashback", "cashback not credited for my order",
       "cashback kab milega", "promised cashback missing"),
    _d("Instant discount", "Offers & Cashback", "Instant discount", "PAY",
       "bank instant discount not applied", "instant discount missing", "card offer not applied at checkout",
       "discount nahi laga", "10 percent bank offer not given"),
    _d("Affiliate Offers", "Offers & Cashback", "Affiliate Offers", "PAY",
       "affiliate offer not working", "coupon from partner site not applied", "affiliate link discount missing",
       "referral offer not credited"),
    # ---------------- Shopzilla Related (account) ----------------
    _d("Signup Issues", "Shopzilla Related", "Signup Issues", "ACC",
       "cannot sign up", "registration otp not received", "unable to create account", "signup nahi ho raha",
       "new account creation error"),
    _d("Unable to Login", "Shopzilla Related", "Unable to Login", "ACC",
       "i cannot login", "login otp not coming", "forgot password", "account locked cannot log in",
       "login nahi ho raha", "app keeps logging me out"),
    _d("Account updation", "Shopzilla Related", "Account updation", "ACC",
       "change my registered email", "update my phone number on account", "change name on my profile",
       "account details update karna hai", "update my address book"),
    _d("Other Account Related Issues", "Shopzilla Related", "Other Account Related Issues", "ACC",
       "delete my account", "account deactivated", "problem with my shopzilla account", "account blocked why"),
    _d("Shopzila Premium Related", "Shopzilla Related", "Shopzila Premium Related", "ACC",
       "premium membership benefits", "cancel my shopzilla premium", "premium charged but not activated",
       "plus membership kya hai", "premium renewal"),
    _d("Shopzilla Rewards", "Shopzilla Related", "Shopzilla Rewards", "PAY",
       "supercoins not credited", "how to use supercoins", "rewards points missing", "supercoins expire kab",
       "redeem my rewards"),
    _d("General Enquiry (Shopzilla Related)", "Shopzilla Related", "General Enquiry", "POL",
       "general question about shopzilla", "what are your customer care hours", "how does shopzilla work",
       "shopzilla ke baare mein jaankari", "is shopzilla safe to buy from"),
    # ---------------- App / website ----------------
    _d("Issues with Shopzilla App", "App/website", "Issues with Shopzilla App", "ACC",
       "app is crashing", "shopzilla app not opening", "app is very slow", "app hang ho raha hai",
       "cannot add to cart in app"),
    _d("App/website Related", "App/website", "App/website Related", "ACC",
       "website not loading", "error on the website checkout", "site is down", "website pe error aa raha"),
    # ---------------- Product Queries ----------------
    _d("Product Specific Information", "Product Queries", "Product Specific Information", "POL",
       "what are the specifications of this {item}", "is this phone 5g", "does it come with a charger",
       "product details batao", "size chart for this shirt", "is the {item} original"),
    _d("Warranty related", "Product Queries", "Warranty related", "POL",
       "what is the warranty on my {item}", "warranty claim process", "is warranty included",
       "warranty kitne saal ki hai", "extended warranty options"),
    _d("Life Insurance", "Product Queries", "Life Insurance", "POL",
       "tell me about life insurance plans", "life insurance policy on shopzilla", "buy life insurance",
       "insurance premium query"),
    _d("Policy Related", "Product Queries", "Policy Related", "POL",
       "insurance policy document", "my insurance policy details", "policy number not received",
       "claim on device protection policy"),
    # ---------------- Feedback ----------------
    _d("UnProfessional Behaviour", "Feedback", "UnProfessional Behaviour", "ESC",
       "delivery boy was rude", "your agent misbehaved with me", "courier person shouted at me",
       "delivery executive asked for extra money", "agent ne badtameezi ki", "very unprofessional support staff"),
    # ---------------- Onboarding ----------------
    _d("Seller onboarding", "Onboarding related", "Seller onboarding", "ACC",
       "how do i become a seller", "seller registration help", "i want to sell on shopzilla",
       "seller account kaise banaye", "onboarding as a seller"),
    _d("Commission related", "Onboarding related", "Commission related", "POL",
       "what commission does shopzilla charge sellers", "seller commission rates", "commission deducted wrong"),
    # ---------------- Others ----------------
    _d("Call back request", "Others", "Call back request", "ACC",
       "please call me back", "i want a call back", "can someone call me", "mujhe call karo",
       "request a callback from support"),
    _d("Call disconnected", "Others", "Call disconnected", "ESC",
       "my call got disconnected", "the agent hung up on me", "call cut ho gaya", "call dropped while talking"),
    _d("Non Order related", "Others", "Non Order related", "POL",
       "this is not about an order", "question not related to any order", "non order query"),
    _d("Others", "Others", "Others", "POL",
       "something else", "other issue", "i have a different problem", "kuch aur problem hai"),
]

LABELS: list[str] = [d.label for d in TAXONOMY]
BY_LABEL: dict[str, IntentDef] = {d.label: d for d in TAXONOMY}


def label_for(category: str, sub_category: str) -> str:
    for d in TAXONOMY:
        if d.category == category and d.sub_category == sub_category:
            return d.label
    return sub_category


# Secondary policy prefixes per label (clauses for these also get a smaller boost).
LABEL_EXTRA_PREFIXES: dict[str, list[str]] = {
    "Damaged": ["ORD"], "Wrong": ["ORD"], "Missing": ["ORD"], "Product related Issues": ["ORD"],
    "Technician Visit": ["ORD"], "Installation/demo": ["RET"], "Invoice request": ["ORD"],
    "Billing Related": ["ORD"], "Delayed": ["CMP"], "Seller Cancelled Order": ["CMP"],
    "UnProfessional Behaviour": ["TONE"], "Product Specific Information": ["BOT"],
    "Warranty related": ["RET"], "Fraudulent User": ["BOT"], "Call disconnected": ["ACC"],
    "Return cancellation": ["CAN"], "e-Gift Voucher": ["RET"], "Affiliate Offers": ["RET"],
}

# Guardrail / BOT clauses pinned into the context for each policy group (ids from data/guidelines.md).
# Ids that do not exist in the loaded corpus are ignored (e.g. with the dev sample file).
PINNED_CLAUSES: dict[str, list[str]] = {
    "ORD": ["BOT-12.4", "CMP-6.1"],
    "RET": ["RET-4.1", "BOT-12.4"],
    "REF": ["REF-5.1", "ESC-11.2"],
    "CMP": ["CMP-6.1", "PRM-13.2"],
    "CAN": ["CAN-7.1", "REF-5.1"],
    "PAY": ["FRD-10.1", "BOT-12.4"],
    "ACC": ["FRD-10.1", "BOT-12.5"],
    "FRD": ["FRD-10.3", "ESC-11.2"],
    "ESC": ["ESC-11.4", "TONE-2.4"],
    "POL": ["BOT-12.7", "BOT-12.9"],
}
# Extra pins driven by complexity signals.
SIGNAL_PINS: dict[str, list[str]] = {
    "anger": ["TONE-2.4"], "legal_threat": ["ESC-11.2"], "human_request": ["ESC-11.5"],
    "high_value": ["ESC-11.3"], "safety": ["ESC-11.2"], "comp_above_cap": ["CMP-6.6"],
    "fraud": ["FRD-10.3"], "multi_intent": ["ESC-11.3"],
}
# Fallback prefixes (used when a pinned id is absent, e.g. dev guidelines file).
ALWAYS_INCLUDE_PREFIXES: dict[str, list[str]] = {
    "REF": ["REF", "ESC"], "ORD": ["CMP", "BOT"], "RET": ["RET", "BOT"], "CAN": ["CAN", "REF"],
    "PAY": ["PAY", "BOT"], "ACC": ["ACC", "BOT"], "FRD": ["FRD", "ESC"], "ESC": ["ESC", "TONE"],
    "POL": ["POL", "BOT"], "CMP": ["CMP", "BOT"],
}
