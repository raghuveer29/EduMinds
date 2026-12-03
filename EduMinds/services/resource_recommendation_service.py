"""
EduMinds AI - Personalized Local Resource Recommendation Engine
Calculates dynamic relevance scores for database resources based on
the logged-in student's real academic signals without database schema changes.

Stage 5D: Implements SAFE scoring improvements (SAFE-1 to SAFE-7):
- SAFE-1: Signal deduplication across normalized topic lists.
- SAFE-2: Per-context scoring cap (max +60 for context/roadmap/need block).
- SAFE-3: Career goal token fallback reduced to +8.
- SAFE-4: Preference bonuses gated by base_topical_score >= 5.
- SAFE-5: Department weight reduced to +5.
- SAFE-6: Exam preference double-counting eliminated (+10 max).
- SAFE-7: Consumes practice_counts directly from shared context (0 duplicate DB queries).
"""

import re

ALIASES = {
    "dsa": ["dsa", "data structure", "algorithm", "tree", "graph", "sorting", "array", "stack", "queue", "leetcode"],
    "python": ["python", "py", "pandas", "numpy", "django", "flask", "scripting"],
    "java": ["java", "spring", "jvm", "oracle java"],
    "web": ["web", "html", "css", "js", "javascript", "react", "frontend", "backend", "full stack", "mdn"],
    "ai": ["ai", "machine learning", "ml", "deep learning", "neural", "artificial intelligence", "data science"],
    "math": ["math", "mathematics", "calculus", "linear algebra", "probability", "statistics", "khan academy"],
}


def get_personalized_resources(username, database_manager, limit=6, current_query=None):
    """
    Returns top personalized resource items from the local database for the current student.
    Returns a list of dicts, each enhanced with 'recommendation_reason' and 'recommendation_score'.
    Prioritizes current_query topics above persistent profile context when current_query is provided.
    """
    if not username:
        return []

    # Build shared student context (Stage 5C / Stage 5D)
    try:
        from services.student_context_service import build_student_context
        ctx = build_student_context(username, database_manager)
    except Exception:
        ctx = _empty_fallback_context()

    # Parse explicit current query/intent if provided
    query_has_explicit_tech = False
    explicit_tech_found = None
    query_tokens = []
    
    if current_query:
        cq = current_query.lower()
        known_techs = ["python", "java", "dsa", "data structure", "algorithm", "web", "html", "css", "js", "javascript", "react", "ai", "machine learning", "math", "sql"]
        for tech in known_techs:
            if tech in cq:
                query_has_explicit_tech = True
                explicit_tech_found = tech
                break
        
        stop_words = {"what", "resources", "should", "start", "with", "want", "prepare", "give", "help", "learn", "study", "developer", "career", "topic", "need", "like", "explain", "best", "some", "good", "for", "the", "and"}
        raw_tokens = re.findall(r'\b[a-zA-Z]{2,}\b', cq)
        query_tokens = [t for t in raw_tokens if t not in stop_words]

    # Unpack context into local variables for the ranking engine
    lp_last_topic    = ctx.get("last_topic", "")
    current_topics   = ctx.get("current_topics", [])

    # Roadmap: distinguish pending (high priority) vs completed (lower priority)
    normalized_plan      = set(ctx.get("pending_roadmap_topics", []))
    normalized_completed = set(ctx.get("completed_roadmap_topics", []))

    normalized_revision  = set(ctx.get("revision_topics", []))
    normalized_weak      = set(ctx.get("weak_topics", []))
    normalized_low_perf  = set(ctx.get("low_performance_subjects", []))
    normalized_mastered  = set(ctx.get("mastered_topics", []))
    normalized_strong    = set(ctx.get("strong_topics", []))
    normalized_recent    = set(ctx.get("recent_practice_topics", []))
    high_need_topics     = set(ctx.get("high_need_topics", []))

    skill  = ctx.get("target_skill", "")
    dept   = ctx.get("department", "")

    career_goals = ctx.get("career_goals", [])
    goal_map = {g["title"].lower().strip(): g["title"]
                for g in career_goals if g.get("title")}
    goal_texts = [
        "{} {}".format(g.get("title", ""), g.get("description", "")).lower().strip()
        for g in career_goals if g.get("title")
    ]

    lp_style          = ctx.get("learning_style", "")
    lp_likes_code     = 1 if ctx.get("likes_code", True) else 0
    lp_likes_examples = 1 if ctx.get("likes_examples", True) else 0
    lp_likes_diagrams = 1 if ctx.get("likes_diagrams", True) else 0
    lp_likes_exam_answers = 1 if ctx.get("likes_exam_answers", True) else 0

    # Stage 5C/5D: active preferences & practice_counts (SAFE-7)
    active_preferences = ctx.get("active_preferences", set())
    practice_counts    = ctx.get("practice_counts", {})

    # Fetch All Local Database Resources
    resources = []
    if hasattr(database_manager, 'get_all_resources'):
        try:
            resources = database_manager.get_all_resources() or []
        except Exception:
            resources = []

    def matches_keyword(keyword, text):
        kw = keyword.lower()
        if kw in text:
            return True
        if kw in ALIASES:
            return any(alias in text for alias in ALIASES[kw])
        return False

    scored_resources = []

    for res in resources:
        score = 0
        reasons = []  # List of tuples: (priority_weight, reason_text)

        r_title = (res.get('title') or '').lower()
        r_cat   = (res.get('category') or '').lower()
        r_desc  = (res.get('description') or '').lower()
        r_text  = "{} {} {}".format(r_title, r_cat, r_desc)

        base_topical_score = 0

        # ---------------------------------------------------------------------
        # 0. EXPLICIT CURRENT QUERY / INTENT MATCH (Top Priority: +100)
        # ---------------------------------------------------------------------
        if current_query:
            cq_text = current_query.lower()
            if r_cat and r_cat in cq_text:
                score += 100
                base_topical_score += 100
                reasons.append((100, f"Directly matches your current question: {res.get('category') or r_cat.title()}"))
            elif explicit_tech_found and matches_keyword(explicit_tech_found, r_text):
                score += 90
                base_topical_score += 90
                reasons.append((90, f"Directly matches your requested topic: {explicit_tech_found.title()}"))
            else:
                matched_tokens = [t for t in query_tokens if matches_keyword(t, r_text)]
                if matched_tokens:
                    score += 50
                    base_topical_score += 50
                    reasons.append((50, f"Matches key topics in your question ({', '.join(matched_tokens[:3])})"))

        # ---------------------------------------------------------------------
        # 1 & 2. CURRENT CONTEXT, ROADMAP & ACADEMIC NEED (Capped at +60 max: SAFE-2)
        # ---------------------------------------------------------------------
        context_need_raw = 0

        # Match lp_last_topic (+40)
        if lp_last_topic and matches_keyword(lp_last_topic, r_text):
            context_need_raw += 40
            reasons.append((40, "Matches your last discussed topic: {}".format(lp_last_topic.title())))

        # Stage 5C: additional current-context topics (+35, first match only)
        if not (lp_last_topic and matches_keyword(lp_last_topic, r_text)):
            for ct in current_topics:
                if ct != lp_last_topic and matches_keyword(ct, r_text):
                    context_need_raw += 35
                    reasons.append((35, "Matches a topic you recently studied: {}".format(ct.title())))
                    break

        # Active pending roadmap topic (+35)
        for pt in normalized_plan:
            if matches_keyword(pt, r_text):
                context_need_raw += 35
                reasons.append((35, "Matches your current roadmap topic: {}".format(pt.title())))
                break

        # Revision topics (+30)
        for rt in normalized_revision:
            if matches_keyword(rt, r_text):
                context_need_raw += 30
                reasons.append((30, "Matches a topic you need to revise: {}".format(rt.title())))
                break

        # Weak Topics (+25)
        for wt in normalized_weak:
            if matches_keyword(wt, r_text):
                context_need_raw += 25
                reasons.append((25, "Helps improve your weak topic: {}".format(wt.title())))
                break

        # Stage 5C: High-need topics (+20, distinct from weak)
        for hnt in high_need_topics:
            if hnt not in normalized_weak and matches_keyword(hnt, r_text):
                context_need_raw += 20
                reasons.append((20, "You have practiced this topic multiple times - additional help may be useful: {}".format(hnt.title())))
                break

        # Low-performance subject improvement (+20)
        for lps in normalized_low_perf:
            if matches_keyword(lps, r_text):
                context_need_raw += 20
                reasons.append((20, "Helps strengthen a subject where your score is low: {}".format(lps.title())))
                break

        # SAFE-2: Cap combined context + roadmap + need contribution at +60 max
        capped_context_need = min(60, context_need_raw)
        score += capped_context_need
        base_topical_score += capped_context_need

        # ---------------------------------------------------------------------
        # 3. STUDENT GOALS & TARGET SKILL
        # ---------------------------------------------------------------------
        # Target Skill Match (+25) — ONLY if current query does NOT explicitly ask for a DIFFERENT technology
        if skill and matches_keyword(skill, r_text):
            if not (query_has_explicit_tech and explicit_tech_found and not matches_keyword(explicit_tech_found, r_text)):
                score += 25
                base_topical_score += 25
                reasons.append((25, "Aligned with your target skill: {}".format(skill.title())))

        # Career Goal Match (+20 for exact title, +8 for token fallback: SAFE-3)
        for gt_title, original_title in goal_map.items():
            if matches_keyword(gt_title, r_text):
                score += 20
                base_topical_score += 20
                reasons.append((20, "Aligned with your active career goal: {}".format(original_title)))
                break
        else:
            # Fallback to token overlap check (+8: SAFE-3)
            for gt in goal_texts:
                tokens = [w for w in re.split(r'\W+', gt) if len(w) > 3]
                if any(t in r_text for t in tokens):
                    score += 8
                    base_topical_score += 8
                    reasons.append((8, "Aligned with your active career goals"))
                    break

        # ---------------------------------------------------------------------
        # 4. BEHAVIORAL SIGNALS
        # ---------------------------------------------------------------------
        # Recent Practice Activity Match (+10)
        for rt in normalized_recent:
            if matches_keyword(rt, r_text):
                score += 10
                base_topical_score += 10
                reasons.append((10, "Supports a topic you recently practiced: {}".format(rt.title())))
                break

        # Repeated practice boost (last 20 attempts)
        for pt_clean, count in practice_counts.items():
            if count > 1 and matches_keyword(pt_clean, r_text):
                # +10 per repeat attempt, capped at +30
                repeat_boost = min(30, (count - 1) * 10)
                score += repeat_boost
                base_topical_score += repeat_boost
                reasons.append((10 + repeat_boost, "Supports a topic you have practiced repeatedly: {}".format(pt_clean.title())))
                break

        # Department / Branch Match (+5: SAFE-5)
        if dept and matches_keyword(dept, r_text):
            score += 5
            base_topical_score += 5
            reasons.append((5, "Relevant to your {} department".format(dept.title())))

        # ---------------------------------------------------------------------
        # 5. LEARNING PREFERENCE BONUSES (SAFE-4: Gated by base_topical_score >= 5)
        # ---------------------------------------------------------------------
        if base_topical_score >= 5:
            if lp_likes_code == 1:
                code_keywords = ["code", "github", "snippet", "example", "programming", "implementation", "repository", "syntax", "script"]
                if any(ck in r_text for ck in code_keywords):
                    score += 10
                    reasons.append((10, "Matches your preference for code examples"))

            if lp_likes_examples == 1:
                example_keywords = ["example", "tutorial", "guide", "sample", "how-to", "walkthrough", "step-by-step"]
                if any(ek in r_text for ek in example_keywords):
                    score += 10
                    reasons.append((10, "Matches your preference for tutorials and examples"))

            if lp_likes_diagrams == 1:
                diagram_keywords = ["diagram", "visual", "chart", "graph", "illustration", "flowchart", "infographic", "image"]
                if any(dk in r_text for dk in diagram_keywords):
                    score += 10
                    reasons.append((10, "Matches your preference for diagrams and visual materials"))

            # SAFE-6: Unified Exam Preference Check (+10 max, eliminates double-counting)
            if lp_likes_exam_answers == 1 or "exam_focused" in active_preferences:
                exam_keywords = ["exam", "test", "quiz", "mock", "practice question", "prep", "syllabus", "past paper", "question bank"]
                if any(ek in r_text for ek in exam_keywords):
                    score += 10
                    reasons.append((10, "Matches your preference for exam-oriented materials"))

            # Learning Style: Visual
            if lp_style == "visual":
                visual_keywords = ["video", "youtube", "diagram", "visual", "infographic", "watch"]
                if any(vk in r_text for vk in visual_keywords):
                    score += 10
                    reasons.append((10, "Aligned with your visual learning style"))

            if "interview_focused" in active_preferences:
                interview_kw = ["interview", "placement", "hr", "technical interview", "career", "job prep"]
                if any(ik in r_text for ik in interview_kw):
                    score += 10
                    reasons.append((10, "Matches your interview preparation focus"))

        # ---------------------------------------------------------------------
        # 6. MASTERED TOPICS & DEPRIORITIZATION
        # ---------------------------------------------------------------------
        is_mastered = False
        for mt in normalized_mastered:
            if matches_keyword(mt, r_text):
                is_mastered = True
                break

        if is_mastered:
            advanced_keywords = ["advanced", "deep dive", "expert", "masterclass", "expert-level", "advanced guide", "in-depth"]
            is_advanced = any(ak in r_text for ak in advanced_keywords)
            if not is_advanced:
                score -= 20

        # Strong topics mild deprioritization (-5)
        for st in normalized_strong:
            if (st not in normalized_mastered
                    and st not in normalized_weak
                    and st not in normalized_revision
                    and matches_keyword(st, r_text)):
                score -= 5
                break

        # Completed roadmap task mild penalty (-8)
        for ct in normalized_completed:
            if matches_keyword(ct, r_text):
                score -= 8
                break

        if score > 0 and reasons:
            # Sort reasons by priority descending to select the strongest reason
            reasons.sort(key=lambda x: x[0], reverse=True)
            item = dict(res)
            item['recommendation_score'] = score
            item['recommendation_reason'] = reasons[0][1]
            scored_resources.append(item)

    scored_resources.sort(key=lambda x: x['recommendation_score'], reverse=True)
    return scored_resources[:limit]


def _empty_fallback_context():
    """
    Emergency fallback context if the shared context builder fails completely.
    Returns the minimal empty structure so the scoring loop still runs safely.
    """
    return {
        "last_topic": "",
        "current_topics": [],
        "pending_roadmap_topics": [],
        "completed_roadmap_topics": [],
        "revision_topics": [],
        "weak_topics": [],
        "low_performance_subjects": [],
        "mastered_topics": [],
        "strong_topics": [],
        "recent_practice_topics": [],
        "high_need_topics": [],
        "target_skill": "",
        "department": "",
        "career_goals": [],
        "goal_tokens": set(),
        "learning_style": "",
        "likes_code": True,
        "likes_examples": True,
        "likes_diagrams": True,
        "likes_exam_answers": True,
        "active_preferences": set(),
        "practice_counts": {},
    }
