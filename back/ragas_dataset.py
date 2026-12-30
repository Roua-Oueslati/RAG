# backend/ragas_dataset.py
# Questions et vérités terrain (ground truths) optimisées sur les circulaires BCT réellement indexées.

test_dataset = [
    {
        "question": "Quel est l'objet de la circulaire BCT n°2026-05 du 24 avril 2026 ?",
        "ground_truth": "La circulaire BCT n°2026-05 a pour objet de fixer la liste des institutions adhérentes à la Plateforme Electronique Unique des Chèques.",
    },
    {
        "question": "Quelles sont les institutions adhérentes à la Plateforme Electronique Unique des Chèques selon la circulaire BCT n°2026-05 ?",
        "ground_truth": "Les institutions adhérentes incluent notamment Al Baraka Bank Tunisie, ALUBAF, Amen Bank, BIAT, BNA, Banque de Tunisie, STB, Attijari Bank, BH Bank, Zitouna Bank, Wifak Bank et QNB.",
    },
    {
        "question": "Quel est l'objet de la circulaire aux banques n°2020-19 du 5 octobre 2020 ?",
        "ground_truth": "La circulaire n°2020-19 a pour objet la mise en place de mesures exceptionnelles de soutien aux entreprises et professionnels opérant dans les secteurs impactés par la pandémie de COVID-19.",
    },
    {
        "question": "A quoi sert l'Attestation Bancaire d'Investissement selon la circulaire BCT n°2018-14 ?",
        "ground_truth": "L'Attestation Bancaire d'Investissement sert notamment comme justificatif pour le transfert des revenus ou du produit de cession et de liquidation de l'investissement.",
    },
    {
        "question": "Quel est le sujet de l'annexe 5 de la circulaire BCT n°2025-17 du 22 décembre 2025 ?",
        "ground_truth": "L'annexe 5 de la circulaire n°2025-17 concerne les statistiques relatives aux déclarations effectuées à la CTAF à la clôture de l'exercice.",
    },
    {
        "question": "Quel est l'objet de la circulaire aux banques n°2025-07 du 7 avril 2025 ?",
        "ground_truth": "La circulaire aux banques n°2025-07 a pour objet la réglementation des conditions de banque.",
    },
    {
        "question": "Quelles sont les exigences fixées par la circulaire aux banques n°2022-08 ?",
        "ground_truth": "La circulaire n°2022-08 fixe les exigences minimales et les règles de contrôle interne que les banques et les établissements financiers doivent respecter.",
    },
    {
        "question": "ما هو موضوع المنشور عدد 6 لسنة 2026 الصادر عن البنك المركزي التونسي ؟",
        "ground_truth": "موضوع المنشور عدد 6 لسنة 2026 هو شروط وإجراءات تسوية الديون الفلاحية المتعثرة.",
    },
]