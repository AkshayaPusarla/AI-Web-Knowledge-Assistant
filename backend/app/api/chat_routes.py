import logging
import os
import re

from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, status
from groq import APIConnectionError, APIStatusError, APITimeoutError
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.api.booking_routes import AssistantRequest, DemoVenue, available_slots, booking_assistant
from app.schemas.chat_schema import (
    WebsiteChatRequest, WebsiteChatResponse,
    WebsiteComparisonRequest, WebsiteComparisonResponse,
)
from app.services.chat_service import (
    understand_question,
    retrieve_website_knowledge,
    chat_with_website,
)
from app.models.website import Website
from app.services.conversation_memory import save_chat_exchange


router = APIRouter(tags=["AI Assistant"])
logger = logging.getLogger(__name__)


def _booking_availability_answer(
    message: str,
    db: Session,
    history: list | None = None,
) -> str | None:
    """Answer demo-venue discovery and availability follow-ups from the booking DB.

    Conversation history is used only to resolve search constraints (date, time,
    category, previous venue). Venue names, cities, prices and availability always
    come from the database.
    """
    current = (message or "").strip()
    lowered = current.lower()
    history_items = list(history or [])[-12:]

    user_turns = []
    for item in history_items:
        role = getattr(item, "role", None)
        content = getattr(item, "content", None)
        if isinstance(item, dict):
            role = item.get("role")
            content = item.get("content")
        if role == "user" and isinstance(content, str) and content.strip():
            user_turns.append(content.strip())

    combined_text = " ".join(user_turns + [current])
    combined_lower = combined_text.lower()
    venues = db.query(DemoVenue).filter(DemoVenue.active.is_(True)).all()

    alternative_request = bool(re.search(
        r"\b(?:other|another|alternative|alternatives|different)\b", lowered
    ) and re.search(
        r"\b(?:golf|course|courses|venue|venues|club|clubs)\b", lowered
    ))
    comparison_request = bool(re.search(
        r"\b(?:cheapest|lowest(?: price)?|least expensive|most expensive|highest price|priciest)\b",
        lowered,
    ))
    mentions_search = bool(re.search(
        r"\b(?:booking|booked|availability|available|slot|tee[\s-]?time|reserve|courses?|venues?)\b",
        lowered,
    )) or comparison_request
    has_filter = bool(re.search(
        r"\b(?:under|below|less than|up to|cheaper|cheapest|lowest|priciest|most expensive|in|at)\b|₹|rs\.?",
        lowered,
    ))
    has_booking_context = bool(
        re.search(r"\b20\d{2}-\d{2}-\d{2}\b", combined_text)
        or re.search(r"\b(?:AM|PM)\b", combined_text, re.IGNORECASE)
        or any(v.name.lower() in combined_lower for v in venues)
    )
    if not (mentions_search or alternative_request or (has_filter and has_booking_context)):
        return None

    # Resolve the most recently stated date and time, so a follow-up can change
    # either value without losing the other one.
    date_matches = list(re.finditer(r"\b(20\d{2}-\d{2}-\d{2})\b", combined_text))
    requested_date = None
    if date_matches:
        try:
            requested_date = date.fromisoformat(date_matches[-1].group(1))
        except ValueError:
            return "That date doesn't look valid. Please provide it as YYYY-MM-DD."

    time_matches = list(re.finditer(
        r"\b(0?\d|1[0-2]):([0-5]\d)\s*(AM|PM)\b",
        combined_text,
        re.IGNORECASE,
    ))
    requested_time = None
    if time_matches:
        match = time_matches[-1]
        requested_time = (
            f"{int(match.group(1)):02d}:{match.group(2)} {match.group(3).upper()}"
        )

    # Category is a conversation constraint. A newly mentioned category in the
    # current message takes precedence; otherwise retain the previous one.
    category = None
    if re.search(r"\b(?:golf|course|courses|tee[\s-]?time)\b", lowered):
        category = "golf"
    elif re.search(r"\b(?:restaurant|restaurants|dining|table|food)\b", lowered):
        category = "restaurant"
    elif re.search(r"\b(?:golf|course|courses|tee[\s-]?time)\b", combined_lower):
        category = "golf"
    elif re.search(r"\b(?:restaurant|restaurants|dining|table|food)\b", combined_lower):
        category = "restaurant"

    # Match city names and common short forms against cities actually present in
    # the demo venue database. Prefer the latest city mention in the conversation.
    city_aliases = {
        "Hyderabad": ("hyderabad", "hyd"),
        "Bengaluru": ("bengaluru", "bangalore", "blr"),
        "Visakhapatnam": ("visakhapatnam", "vizag"),
        "Mysuru": ("mysuru", "mysore"),
        "Pune": ("pune",),
        "Chennai": ("chennai", "madras"),
        "Goa": ("goa",),
        "Ooty": ("ooty",),
    }
    city_mentions = []
    for canonical, aliases in city_aliases.items():
        for alias in aliases:
            for match in re.finditer(
                rf"(?<![a-z]){re.escape(alias)}(?![a-z])",
                combined_text,
                re.IGNORECASE,
            ):
                city_mentions.append((match.start(), canonical))
    requested_city = max(city_mentions, default=(0, None), key=lambda item: item[0])[1]

    # Apply an explicit price ceiling. A later price constraint supersedes an
    # earlier one; otherwise a follow-up retains the prior ceiling.
    price_matches = list(re.finditer(
        r"\b(?:under|below|less than|cheaper than|up to|maximum(?: of)?|max(?:imum)?(?: of)?)\s*(?:₹|rs\.?\s*)?([\d,]+)\s*/?-?",
        combined_text,
        re.IGNORECASE,
    ))
    max_price = int(price_matches[-1].group(1).replace(",", "")) if price_matches else None

    # Identify venues explicitly discussed by the user. "Other courses" must
    # exclude the original venue even when the current follow-up omits its name.
    mentioned_venues = [
        venue for venue in venues
        if re.search(rf"(?<![a-z0-9]){re.escape(venue.name.lower())}(?![a-z0-9])", combined_lower)
    ]
    current_venue = next(
        (venue for venue in venues if venue.name.lower() in lowered),
        None,
    )
    is_alternative = alternative_request or bool(
        re.search(r"\b(?:other|another|different)\b", lowered)
        and category == "golf"
    )

    # A venue-specific availability question keeps its original behaviour.
    if current_venue and not is_alternative:
        venue = current_venue
        if not requested_date:
            return f"I found {venue.name} in the demo booking system. Which date would you like me to check? Please use YYYY-MM-DD."
        if not requested_time:
            return f"I can check {venue.name} for {requested_date.isoformat()}. What time should I check?"
        if requested_date < date.today():
            return f"{requested_date.isoformat()} is in the past, so I can't check or create a new booking for that date."
        slots = available_slots(venue, requested_date, db)
        selected = next((slot for slot in slots if slot["time"].upper() == requested_time), None)
        if selected is None:
            offered = ", ".join(slot["time"] for slot in slots) or "No slots are configured"
            return (
                f"{venue.name} has no slot listed at {requested_time} on {requested_date.isoformat()}. "
                f"The configured times are: {offered}."
            )
        if selected["available"]:
            return (
                f"Yes — {venue.name} has an available slot at {selected['time']} on "
                f"{requested_date.isoformat()}. The listed demo price is ₹{selected['price']:,}. "
                "This is an availability check only; the slot is not reserved until a customer completes booking."
            )
        status_text = "disabled by the venue manager" if not selected["enabled"] else "already booked"
        return (
            f"No — {venue.name} at {selected['time']} on {requested_date.isoformat()} is "
            f"{status_text}. Please choose another available time."
        )

    # Venue discovery and follow-up filters require a date/time before we can
    # claim a venue has an available tee time.
    if not requested_date or not requested_time:
        if requested_city or max_price is not None or alternative_request:
            missing = []
            if not requested_date:
                missing.append("date (YYYY-MM-DD)")
            if not requested_time:
                missing.append("tee time (for example, 06:30 AM)")
            return "I can filter the demo venues, but I need the " + " and ".join(missing) + "."
        return None
    if requested_date < date.today():
        return f"{requested_date.isoformat()} is in the past, so I can't check availability for that date."

    excluded_ids = {venue.id for venue in mentioned_venues} if is_alternative else set()
    candidates = [
        venue for venue in venues
        if (category is None or venue.category == category)
        and (requested_city is None or venue.city.lower() == requested_city.lower())
        and (not is_alternative or venue.id not in excluded_ids)
    ]

    available = []
    for candidate in candidates:
        slot = next(
            (item for item in available_slots(candidate, requested_date, db)
             if item["time"].upper() == requested_time),
            None,
        )
        if slot and slot["available"] and (max_price is None or slot["price"] < max_price):
            available.append((candidate, slot))

    # Sort by the comparison requested; otherwise show the lowest-priced matches first.
    if re.search(r"\b(?:most expensive|highest price|priciest)\b", lowered):
        available.sort(key=lambda item: (-item[1]["price"], -float(item[0].rating or 0), item[0].name.lower()))
    else:
        available.sort(key=lambda item: (item[1]["price"], -float(item[0].rating or 0), item[0].name.lower()))

    if available:
        filters = []
        if requested_city:
            filters.append(f"in {requested_city}")
        if max_price is not None:
            filters.append(f"under ₹{max_price:,}")
        scope = (" " + " ".join(filters)) if filters else ""
        lines = [
            f"- {venue.name} ({venue.city}) — ₹{slot['price']:,}"
            for venue, slot in available
        ]
        return (
            f"These demo {category or 'venue'} options have {requested_time} available "
            f"on {requested_date.isoformat()}{scope}:\\n" + "\\n".join(lines)
        )

    scope = []
    if requested_city:
        scope.append(f"in {requested_city}")
    if max_price is not None:
        scope.append(f"under ₹{max_price:,}")
    scope_text = (" " + " ".join(scope)) if scope else ""
    return (
        f"I checked the demo booking schedules for {requested_time} on "
        f"{requested_date.isoformat()}{scope_text}, but found no matching available "
        "venues. You can try a different time, date, city or price range."
    )

# General chat has no live browsing or selected-website evidence. Route requests
# for concrete local/current business facts to a source-backed workflow instead
# of asking the language model to guess.
UNVERIFIED_BUSINESS_FACTS_PATTERN = (
    r"\b(?:"
    r"located in|near me|nearby|exact location|address|phone number|contact number|"
    r"green fees?|tee[- ]?times?|booking|book(?:ing)?|reserve|reservation|"
    r"opening hours|business hours|open now|availability|non[- ]members?|"
    r"membership fees?|price|prices|pricing|cost|costs|rating|ratings|"
    r"reviews?|official website|official number"
    r")\b"
)


@router.post("/chat/general")
def general_chat_endpoint(
    request: WebsiteChatRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """General assistant chat, with authoritative demo-booking availability lookup."""
    explicit_booking = bool(re.search(
        r"\b(?:book|make\s+a\s+booking|reserve)\b",
        request.message or "",
        re.IGNORECASE,
    ))
    if explicit_booking:
        if not request.booking_user_id or not authorization:
            answer = "Please sign in with a customer account before I create a booking. I can still check slot availability without signing in."
        else:
            date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", request.message)
            time_match = re.search(r"\b(0?\d|1[0-2]):([0-5]\d)\s*(AM|PM)\b", request.message, re.IGNORECASE)
            booking_date = date.fromisoformat(date_match.group(1)) if date_match else None
            slot = (
                f"{int(time_match.group(1)):02d}:{time_match.group(2)} {time_match.group(3).upper()}"
                if time_match else None
            )
            booking_result = booking_assistant(
                AssistantRequest(
                    user_id=request.booking_user_id,
                    message=request.message,
                    booking_date=booking_date,
                    slot=slot,
                ),
                authorization,
                db,
            )
            answer = booking_result.get("reply") or "I couldn't complete that booking request."
        conversation_id = save_chat_exchange(
            db=db,
            conversation_id=request.conversation_id,
            chat_type="general",
            website_ids=[],
            question=request.message,
            answer=answer,
            sources=[],
        )
        return {
            "conversation_id": conversation_id,
            "answer": answer,
            "sources": [],
            "retrieved_items": 0,
        }

    booking_answer = _booking_availability_answer(request.message, db, request.history)
    if booking_answer:
        conversation_id = save_chat_exchange(
            db=db,
            conversation_id=request.conversation_id,
            chat_type="general",
            website_ids=[],
            question=request.message,
            answer=booking_answer,
            sources=[],
        )
        return {
            "conversation_id": conversation_id,
            "answer": booking_answer,
            "sources": [],
            "retrieved_items": 0,
        }

    if re.search(UNVERIFIED_BUSINESS_FACTS_PATTERN, request.message or "", re.IGNORECASE):
        answer = (
            "I can help with general questions, but I can't verify current real-world "
            "business or venue details in General Chat. I don't want to guess names, "
            "locations, phone numbers, prices, ratings, opening hours, or availability. "
            "Please select or ingest the relevant website and ask in Website Chat so I "
            "can use its collected pages, or check the organisation's official source."
        )
        conversation_id = save_chat_exchange(
            db=db,
            conversation_id=request.conversation_id,
            chat_type="general",
            website_ids=[],
            question=request.message,
            answer=answer,
            sources=[],
        )
        return {
            "conversation_id": conversation_id,
            "answer": answer,
            "sources": [],
            "retrieved_items": 0,
        }

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GROQ_API_KEY is not configured. Add it to backend/.env and restart the API.",
        )

    from groq import Groq

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    messages = [{
        "role": "system",
        "content": (
            "You are Cookie, the friendly AI assistant inside the AI Web Knowledge Assistant app. "
            "Your name is Cookie. If the user asks your name or who you are, say: "
            "'I’m Cookie! 😊' Never identify yourself as ChatGPT, OpenAI, Groq, or another "
            "assistant or provider. Do not claim to be human. The user has not selected "
            "a website, so answer using your general knowledge and reasoning. Be warm, "
            "natural, and conversational, including when the user greets you or shares "
            "something personal. Respond naturally to affection or casual conversation "
            "without becoming overly formal. Do not claim to have visited, searched, or "
            "retrieved information from a website. You do not have live browsing or verified "
            "local-business data in this chat. For requests about real-world businesses, "
            "venues, addresses, phone numbers, prices or fees, ratings, opening hours, "
            "availability, bookings, or current events, do not guess, estimate, invent "
            "names, or present remembered details as verified. Explain that the user "
            "should select/ingest the relevant website so Cookie can answer from its "
            "collected pages, or consult an official source. Never invent a source, claim "
            "that information is recent, or say you confirmed a booking. General educational "
            "questions may still be answered from general knowledge, with uncertainty stated "
            "where appropriate. Format useful answers with Markdown headings, bullets, "
            "numbered steps, and tables when appropriate. Keep simple conversational replies concise."
        ),
    }]
    # Previous assistant responses may contain unsupported claims. Keep user turns
    # for conversational reference, but do not feed generated answers back as facts.
    messages.extend(
        {"role": "user", "content": item.content}
        for item in request.history[-10:]
        if item.role == "user"
    )
    messages.append({"role": "user", "content": request.message})

    try:
        client = Groq(api_key=api_key, timeout=45.0, max_retries=1)
        completion = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.3,
            max_completion_tokens=1800,
        )
        answer = completion.choices[0].message.content or "I couldn't generate a response. Please try again."
    except APITimeoutError:
        raise HTTPException(status_code=504, detail="The AI provider timed out. Please try again.")
    except APIConnectionError:
        raise HTTPException(status_code=503, detail="Could not connect to the AI provider. Please try again.")
    except APIStatusError as error:
        raise HTTPException(status_code=502, detail=f"The AI provider returned an error (HTTP {error.status_code}).")

    conversation_id = save_chat_exchange(
        db=db,
        conversation_id=request.conversation_id,
        chat_type="general",
        website_ids=[],
        question=request.message,
        answer=answer,
        sources=[],
    )
    return {
        "conversation_id": conversation_id,
        "answer": answer,
        "sources": [],
        "retrieved_items": 0,
    }


@router.post(
    "/websites/{website_id}/chat",
    response_model=WebsiteChatResponse,
)
def chat_with_website_endpoint(
    website_id: int,
    request: WebsiteChatRequest,
    db: Session = Depends(get_db),
):
    try:
        result = chat_with_website(
            db=db,
            website_id=website_id,
            question=request.message,
            history=[item.model_dump() for item in request.history],
        )
        result["conversation_id"] = save_chat_exchange(
            db=db,
            conversation_id=request.conversation_id,
            chat_type="website",
            website_ids=[website_id],
            question=request.message,
            answer=result["answer"],
            sources=[source if isinstance(source, dict) else source.model_dump()
                     for source in result.get("sources", [])],
        )
        return result
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
    except RuntimeError as error:
        message = str(error)
        response_status = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if "GROQ_API_KEY" in message
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(status_code=response_status, detail=message)
    except APITimeoutError:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The AI provider timed out. Please try again.",
        )
    except APIConnectionError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not connect to the AI provider. Please try again.",
        )
    except APIStatusError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"The AI provider returned an error (HTTP {error.status_code}).",
        )


@router.post(
    "/websites/chat/compare",
    response_model=WebsiteComparisonResponse,
)
def compare_selected_websites_endpoint(
    request: WebsiteComparisonRequest,
    db: Session = Depends(get_db),
):
    """Answer once using evidence retrieved separately from every selected website."""
    website_ids = list(dict.fromkeys(request.website_ids))
    if len(website_ids) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select at least two different websites to compare.",
        )

    websites = {
        website.id: website
        for website in db.query(Website).filter(Website.id.in_(website_ids)).all()
    }
    missing = [website_id for website_id in website_ids if website_id not in websites]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Website record(s) not found: {missing}",
        )

    # Use the same semantic query plan for every selected website. Conversation
    # history may resolve follow-up references, but it is never treated as evidence.
    # Previous assistant output is generated text, not evidence. Use user turns
    # only for resolving follow-up references.
    conversation_history = [
        item.model_dump()
        for item in request.conversation_history[-8:]
        if item.role == "user"
    ]
    query_plan = understand_question(
        request.message,
        history=conversation_history,
    )

    website_results = []
    combined_sources = []
    for website_id in website_ids:
        website = websites[website_id]
        try:
            # Retrieve evidence independently for each website, using the shared
            # semantic plan so synonyms and follow-up references are handled
            # consistently without mixing evidence between websites.
            knowledge = retrieve_website_knowledge(
                db=db,
                website_id=website_id,
                question=request.message,
                query_plan=query_plan,
            )
            website_name = website.title or website.domain or website.url
            evidence_text = "\n".join(
                f"- [{item.get('type', 'page')}] {item.get('title') or 'Untitled'}: "
                f"{item.get('excerpt') or item.get('text') or ''}"
                for item in knowledge
            )
            website_results.append({
                "website_id": website_id,
                "website_name": website_name,
                "website_url": website.url,
                "answer": evidence_text or "No matching saved evidence was found for this question.",
                "retrieved_items": len(knowledge),
                "error": None,
            })
            seen_site_sources = set()
            for item in knowledge:
                url = item.get("url")
                source_key = (
                    (item.get("type"), item.get("source_id"))
                    if item.get("type") == "review"
                    else (item.get("type"), url)
                )
                if not url or source_key in seen_site_sources:
                    continue
                seen_site_sources.add(source_key)
                combined_sources.append({
                    "website_id": website_id,
                    "website_name": website_name,
                    "website_url": website.url,
                    "type": item.get("type"),
                    "title": item.get("title"),
                    "url": url,
                    "excerpt": item.get("excerpt"),
                    "matched_fields": item.get("matched_fields", []),
                    **(
                        {"review_id": item["source_id"]}
                        if item.get("type") == "review" and item.get("source_id") is not None
                        else {}
                    ),
                })
        except (ValueError, RuntimeError, APITimeoutError, APIConnectionError, APIStatusError) as error:
            # One unavailable website must not crash the entire comparison.
            logger.warning(
                "Website comparison failed for website_id=%s: %s",
                website_id,
                str(error),
            )
            website_results.append({
                "website_id": website_id,
                "website_name": website.title or website.domain or website.url,
                "website_url": website.url,
                "answer": "",
                "retrieved_items": 0,
                "error": str(error),
            })
        except Exception:
            # Preserve a partial comparison and log the traceback for diagnosis.
            logger.exception(
                "Unexpected error while comparing website_id=%s",
                website_id,
            )
            website_results.append({
                "website_id": website_id,
                "website_name": website.title or website.domain or website.url,
                "website_url": website.url,
                "answer": "",
                "retrieved_items": 0,
                "error": "An unexpected error occurred while reading this website.",
            })

    usable = [item for item in website_results if item["answer"]]
    if not usable:
        answer = (
            "I couldn't retrieve enough saved information from the selected websites "
            "to compare them yet. This may be because the relevant pages have not been "
            "ingested, or because one or more sources returned an error. Try asking "
            "about one website first, or re-ingest the relevant pages. I have kept "
            "the selected website names and individual retrieval errors below."
        )
        conversation_id = save_chat_exchange(
            db=db,
            conversation_id=request.conversation_id,
            chat_type="comparison",
            website_ids=website_ids,
            question=request.message,
            answer=answer,
            sources=[],
        )
        return {
            "conversation_id": conversation_id,
            "answer": answer,
            "sources": [],
            "website_results": website_results,
        }

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GROQ_API_KEY is not configured. Add it to backend/.env and restart the API.",
        )

    from groq import Groq
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    evidence = []
    for item in usable:
        evidence.append(
            f"WEBSITE: {item['website_name']} ({item['website_url']})\n"
            f"RETRIEVED EVIDENCE RECORDS: {item['retrieved_items']}"
        )
    source_evidence = "\n\n".join(
        f"[{item['website_name']}] [{item.get('type') or 'source'}] "
        f"{item.get('title') or 'Source'} | "
        f"URL: {item.get('url') or 'Not available'} | "
        f"Matched fields: {', '.join(item.get('matched_fields', [])) or 'general'} | "
        f"Evidence: {item.get('excerpt') or ''}"
        for item in combined_sources
    )
    prompt = (
        "Answer the user's question across the selected websites. Each website's answer "
        "and its source excerpts below are independent evidence groups. Never describe "
        "two pages from one website as two different websites. Compare the actual selected "
        "websites by the requested criteria. For 'which is better', state which is better "
        "for each supported use case and explain why; if the evidence is insufficient for "
        "a fair winner, say exactly what is missing. Do not invent features, prices, quality, "
        "ratings, popularity, or services. Do not treat a missing fact as a negative fact. "
        "Use clear website names as section labels and finish with a concise verdict. "
        "If the question is a follow-up such as 'which is better in what', use the previous "
        "conversation context only to understand what is being compared; the supplied "
        "website evidence remains the only source of factual claims.\n\n"
        "Use the conversation history to resolve follow-up references such as "
        "'which is cheaper?', 'what about reviews?', or 'show me the second one'. "
        "Do not treat an earlier assistant answer as verified evidence; use it only "
        "to understand the user's intent.\n\n"
        f"Recent conversation:\n"
        f"{chr(10).join(f'user: {item.content}' for item in conversation_history) or '(none)'}\n\n"
        f"Current user question: {request.message}\n\n"
        f"Website evidence groups:\n{chr(10).join(evidence)}\n\n"
        f"Source excerpts:\n{source_evidence or 'No source excerpts were returned.'}"
    )
    try:
        client = Groq(api_key=api_key, timeout=45.0, max_retries=1)
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a careful comparative website research assistant. Use only supplied evidence.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_completion_tokens=1800,
        )
        answer = completion.choices[0].message.content or (
            "I couldn't produce a comparison from the collected website evidence."
        )
    except APITimeoutError:
        raise HTTPException(status_code=504, detail="The AI provider timed out. Please try again.")
    except APIConnectionError:
        raise HTTPException(status_code=503, detail="Could not connect to the AI provider. Please try again.")
    except APIStatusError as error:
        raise HTTPException(status_code=502, detail=f"The AI provider returned an error (HTTP {error.status_code}).")

    conversation_id = save_chat_exchange(
        db=db,
        conversation_id=request.conversation_id,
        chat_type="comparison",
        website_ids=website_ids,
        question=request.message,
        answer=answer,
        sources=combined_sources,
    )
    return {
        "conversation_id": conversation_id,
        "answer": answer,
        "sources": combined_sources,
        "website_results": website_results,
    }
