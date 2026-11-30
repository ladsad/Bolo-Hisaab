from __future__ import annotations

from datetime import date

from .models import (
    LedgerEntry,
    SalaryBreakdown,
    StaffMember,
    WorkerLang,
    WorkerMessageBundle,
    WorkerMessageVariant,
)

_HI_MONTHS = [
    "",
    "जनवरी",
    "फ़रवरी",
    "मार्च",
    "अप्रैल",
    "मई",
    "जून",
    "जुलाई",
    "अगस्त",
    "सितंबर",
    "अक्टूबर",
    "नवंबर",
    "दिसंबर",
]

_MR_MONTHS = [
    "",
    "जानेवारी",
    "फेब्रुवारी",
    "मार्च",
    "एप्रिल",
    "मे",
    "जून",
    "जुलै",
    "ऑगस्ट",
    "सप्टेंबर",
    "ऑक्टोबर",
    "नोव्हेंबर",
    "डिसेंबर",
]

_PA_MONTHS = [
    "",
    "ਜਨਵਰੀ",
    "ਫ਼ਰਵਰੀ",
    "ਮਾਰਚ",
    "ਅਪ੍ਰੈਲ",
    "ਮਈ",
    "ਜੂਨ",
    "ਜੁਲਾਈ",
    "ਅਗਸਤ",
    "ਸਤੰਬਰ",
    "ਅਕਤੂਬਰ",
    "ਨਵੰਬਰ",
    "ਦਸੰਬਰ",
]

_EN_MONTHS = [
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]


def _fmt_inr(amount: int) -> str:
    return f"₹{amount:,}"


def _fmt_days(days: float) -> str:
    if days == int(days):
        return str(int(days))
    return f"{days:.1f}"


def _date_phrase(entry_date: date, today: date, lang: WorkerLang) -> str:
    diff = (entry_date - today).days
    if lang == "hi":
        base = f"{entry_date.day} {_HI_MONTHS[entry_date.month]}"
        if diff == 0:
            return f"आज ({base})"
        if diff == -1:
            return f"कल ({base})"
        if diff == 1:
            return f"कल ({base})"
        return base
    if lang == "mr":
        base = f"{entry_date.day} {_MR_MONTHS[entry_date.month]}"
        if diff == 0:
            return f"आज ({base})"
        if diff == -1:
            return f"काल ({base})"
        if diff == 1:
            return f"उद्या ({base})"
        return base
    if lang == "pa":
        base = f"{entry_date.day} {_PA_MONTHS[entry_date.month]}"
        if diff == 0:
            return f"ਅੱਜ ({base})"
        if diff in (-1, 1):
            return f"ਕੱਲ੍ਹ ({base})"
        return base
    base = f"{entry_date.day} {_EN_MONTHS[entry_date.month]}"
    if diff == 0:
        return f"today ({base})"
    if diff == -1:
        return f"yesterday ({base})"
    if diff == 1:
        return f"tomorrow ({base})"
    return base


def build_worker_message_bundle(
    staff: StaffMember,
    entry: LedgerEntry,
    breakdown: SalaryBreakdown,
    today: date,
    is_undo: bool = False,
) -> WorkerMessageBundle:
    """Generate short spoken-style worker notifications in Hindi, Marathi, Punjabi, and English."""
    d = date.fromisoformat(entry.entry_date)
    leave_days_str = _fmt_days(breakdown.total_leave_days)
    net_str = _fmt_inr(breakdown.net_payable)

    if is_undo:
        hi_text = (
            f"नमस्ते {staff.name} जी, पिछली एंट्री ({_date_phrase(d, today, 'hi')}) हटा दी गई है। "
            f"इस महीने अब तक {leave_days_str} दिन की छुट्टी है। बाकी देय वेतन {net_str} है।"
        )
        mr_text = (
            f"नमस्कार {staff.name} जी, मागील नोंद ({_date_phrase(d, today, 'mr')}) रद्द केली आहे. "
            f"या महिन्यात आतापर्यंत {leave_days_str} दिवसांची सुट्टी आहे. शिल्लक पगार {net_str} आहे."
        )
        pa_text = (
            f"ਸਤ ਸ੍ਰੀ ਅਕਾਲ {staff.name} ਜੀ, ਪਿਛਲੀ ਐਂਟਰੀ ({_date_phrase(d, today, 'pa')}) ਹਟਾ ਦਿੱਤੀ ਗਈ ਹੈ। "
            f"ਇਸ ਮਹੀਨੇ ਹੁਣ ਤੱਕ {leave_days_str} ਦਿਨ ਦੀ ਛੁੱਟੀ ਹੈ। ਬਾਕੀ ਤਨਖ਼ਾਹ {net_str} ਹੈ।"
        )
        en_text = (
            f"Hello {staff.name}, the previous entry for {_date_phrase(d, today, 'en')} has been cancelled. "
            f"Total leave this month: {leave_days_str} days. Updated payable salary: {net_str}."
        )
    elif entry.entry_type == "full_leave":
        hi_text = (
            f"नमस्ते {staff.name} जी, {_date_phrase(d, today, 'hi')} की पूरे दिन की छुट्टी दर्ज हो गई है। "
            f"{_fmt_inr(entry.amount)} कटे हैं। इस महीने अब तक {leave_days_str} दिन की छुट्टी। "
            f"बाकी वेतन {net_str} है।"
        )
        mr_text = (
            f"नमस्कार {staff.name} जी, {_date_phrase(d, today, 'mr')} ची पूर्ण दिवसाची सुट्टी नोंदवली आहे. "
            f"{_fmt_inr(entry.amount)} कापले गेले. या महिन्यात आतापर्यंत {leave_days_str} दिवसांची सुट्टी. "
            f"शिल्लक पगार {net_str} आहे."
        )
        pa_text = (
            f"ਸਤ ਸ੍ਰੀ ਅਕਾਲ {staff.name} ਜੀ, {_date_phrase(d, today, 'pa')} ਦੀ ਪੂਰੇ ਦਿਨ ਦੀ ਛੁੱਟੀ ਦਰਜ ਹੋ ਗਈ ਹੈ। "
            f"{_fmt_inr(entry.amount)} ਕੱਟੇ ਗਏ ਹਨ। ਇਸ ਮਹੀਨੇ ਹੁਣ ਤੱਕ {leave_days_str} ਦਿਨ ਦੀ ਛੁੱਟੀ। "
            f"ਬਾਕੀ ਤਨਖ਼ਾਹ {net_str} ਹੈ।"
        )
        en_text = (
            f"Hello {staff.name}, full-day leave for {_date_phrase(d, today, 'en')} is recorded. "
            f"{_fmt_inr(entry.amount)} deducted. Leaves this month: {leave_days_str} days. "
            f"Remaining payable salary: {net_str}."
        )
    elif entry.entry_type == "half_leave":
        hi_text = (
            f"नमस्ते {staff.name} जी, {_date_phrase(d, today, 'hi')} की आधे दिन की छुट्टी दर्ज हो गई है। "
            f"{_fmt_inr(entry.amount)} कटे हैं। इस महीने अब तक {leave_days_str} दिन की छुट्टी। "
            f"बाकी वेतन {net_str} है।"
        )
        mr_text = (
            f"नमस्कार {staff.name} जी, {_date_phrase(d, today, 'mr')} ची अर्ध्या दिवसाची सुट्टी नोंदवली आहे. "
            f"{_fmt_inr(entry.amount)} कापले गेले. या महिन्यात आतापर्यंत {leave_days_str} दिवसांची सुट्टी. "
            f"शिल्लक पगार {net_str} आहे."
        )
        pa_text = (
            f"ਸਤ ਸ੍ਰੀ ਅਕਾਲ {staff.name} ਜੀ, {_date_phrase(d, today, 'pa')} ਦੀ ਅੱਧੇ ਦਿਨ ਦੀ ਛੁੱਟੀ ਦਰਜ ਹੋ ਗਈ ਹੈ। "
            f"{_fmt_inr(entry.amount)} ਕੱਟੇ ਗਏ ਹਨ। ਇਸ ਮਹੀਨੇ ਹੁਣ ਤੱਕ {leave_days_str} ਦਿਨ ਦੀ ਛੁੱਟੀ। "
            f"ਬਾਕੀ ਤਨਖ਼ਾਹ {net_str} ਹੈ।"
        )
        en_text = (
            f"Hello {staff.name}, half-day leave for {_date_phrase(d, today, 'en')} is recorded. "
            f"{_fmt_inr(entry.amount)} deducted. Leaves this month: {leave_days_str} days. "
            f"Remaining payable salary: {net_str}."
        )
    else:  # advance
        carry_hi = (
            f"अगले महीने के लिए {_fmt_inr(breakdown.advance_carry_forward)} बाकी रहेंगे।"
            if breakdown.advance_carry_forward > 0
            else "कोई एडवांस बाकी नहीं बचेगा।"
        )
        carry_mr = (
            f"पुढील महिन्यासाठी {_fmt_inr(breakdown.advance_carry_forward)} शिल्लक राहतील."
            if breakdown.advance_carry_forward > 0
            else "पुढील महिन्यासाठी एडवांस शिल्लक नाही."
        )
        carry_pa = (
            f"ਅਗਲੇ ਮਹੀਨੇ ਲਈ {_fmt_inr(breakdown.advance_carry_forward)} ਬਾਕੀ ਰਹਿਣਗੇ।"
            if breakdown.advance_carry_forward > 0
            else "ਅਗਲੇ ਮਹੀਨੇ ਲਈ ਕੋਈ ਐਡਵਾਂਸ ਬਾਕੀ ਨਹੀਂ ਬਚੇਗਾ।"
        )
        carry_en = (
            f"{_fmt_inr(breakdown.advance_carry_forward)} carries forward to next month."
            if breakdown.advance_carry_forward > 0
            else "No advance balance will carry forward."
        )
        d_hi = _date_phrase(d, today, "hi")
        d_mr = _date_phrase(d, today, "mr")
        d_pa = _date_phrase(d, today, "pa")
        d_en = _date_phrase(d, today, "en")
        adv_amt = _fmt_inr(entry.amount)
        rec_amt = _fmt_inr(breakdown.advance_recovery)
        hi_text = (
            f"नमस्ते {staff.name} जी, {d_hi} को {adv_amt} एडवांस दर्ज हो गया है। "
            f"इस महीने {rec_amt} कटेंगे। {carry_hi} बाकी वेतन {net_str} है।"
        )
        mr_text = (
            f"नमस्कार {staff.name} जी, {d_mr} ला {adv_amt} एडवांस नोंदवला आहे. "
            f"या महिन्यात {rec_amt} कापले जातील। {carry_mr} शिल्लक पगार {net_str} आहे."
        ).replace("।", ".")
        pa_text = (
            f"ਸਤ ਸ੍ਰੀ ਅਕਾਲ {staff.name} ਜੀ, {d_pa} ਨੂੰ {adv_amt} ਐਡਵਾਂਸ ਦਰਜ ਹੋ ਗਿਆ ਹੈ। "
            f"ਇਸ ਮਹੀਨੇ {rec_amt} ਕੱਟੇ ਜਾਣਗੇ। {carry_pa} ਬਾਕੀ ਤਨਖ਼ਾਹ {net_str} ਹੈ।"
        )
        en_text = (
            f"Hello {staff.name}, an advance of {adv_amt} on {d_en} is recorded. "
            f"{rec_amt} will be recovered this month. {carry_en} Net payable: {net_str}."
        )

    variants: dict[WorkerLang, WorkerMessageVariant] = {
        "hi": WorkerMessageVariant(lang="hi", tts_lang="hi-IN", label="हिन्दी", text=hi_text),
        "mr": WorkerMessageVariant(lang="mr", tts_lang="mr-IN", label="मराठी", text=mr_text),
        "pa": WorkerMessageVariant(lang="pa", tts_lang="pa-IN", label="ਪੰਜਾਬੀ", text=pa_text),
        "en": WorkerMessageVariant(lang="en", tts_lang="en-IN", label="English", text=en_text),
    }

    return WorkerMessageBundle(
        staff_id=staff.id,
        staff_name=staff.name,
        default_lang=staff.worker_lang,
        variants=variants,
    )
