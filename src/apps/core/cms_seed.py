"""Non-overwriting initial CMS seed built verbatim from docs/content-brief.md."""


def seed_cms_defaults(apps, schema_editor=None):
    """
    Create initial SiteSettings and the About Us page + sections ONLY when absent.
    Never overwrites records that may have been edited or removed in the dashboard.
    """
    SiteSettings = apps.get_model("core", "SiteSettings")
    CmsPage = apps.get_model("core", "CmsPage")
    PageSection = apps.get_model("core", "PageSection")
    SectionItem = apps.get_model("core", "SectionItem")

    if not SiteSettings.objects.exists():
        SiteSettings.objects.create(
            pk=1,
            site_name_en="Layla Farm",
            site_name_ar="مزرعة ليلى",
            tagline_en="Organic • Sustainable • Local",
            tagline_ar="عضوية • مستدامة • محلية",
            mission_quote_en="Growing Nature. Empowering Women. Nurturing Communities.",
            mission_quote_ar="نزرع الطبيعة. نُمكّن المرأة. نرعى المجتمعات.",
            location_en="Nuweiba, South Sinai, Egypt",
            location_ar="نويبع، جنوب سيناء، مصر",
            whatsapp_number="201061015541",
            whatsapp_display="+20 106 101 5541",
            contact_email="[Placeholder]",
            facebook_url="",
            instagram_url="",
            google_maps_url="",
            footer_about_en="[Placeholder] Organic farm, R&D space, and eco-tourism community in Nuweiba, South Sinai.",
            footer_about_ar="[محتوى مؤقت] مزرعة عضوية وبيئية وتعليمية وسياحية في قلب نويبع بجنوب سيناء.",
            is_placeholder=True,
        )

    if not CmsPage.objects.filter(slug="about").exists():
        about_page = CmsPage.objects.create(
            slug="about",
            title_en="About Layla Farm",
            title_ar="من نحن",
            eyebrow_en="Nuweiba · South Sinai · Egypt",
            eyebrow_ar="مزرعة ليلي – نويبع، جنوب سيناء، مصر",
            subtitle_en=(
                "Layla Farm is an organic learning farm in Nuweiba. We grow vegetables, medicinal and aromatic plants, welcome volunteers, and support our local community."
            ),
            subtitle_ar=(
                "مزرعة ليلى مزرعة عضوية للتعلم في نويبع، بنزرع خضر ونباتات طبية وعطرية، ونستقبل المتطوعين، وندعم المجتمع المحلي."
            ),
            meta_description_en=(
                "Learn about Layla Farm in Nuweiba, South Sinai: who we are, our vision, mission, "
                "values, sustainable agriculture, and research & development."
            ),
            meta_description_ar=(
                "تعرف على مزرعة ليلي في نويبع، جنوب سيناء: من نحن، رؤيتنا، رسالتنا، قيمنا، "
                "الزراعة المستدامة، والبحث والتطوير."
            ),
            hero_image_alt_en="[Placeholder] Upload Layla Farm About hero image",
            hero_image_alt_ar="[محتوى مؤقت] يُرجى رفع صورة رئيسية لصفحة من نحن",
            is_published=True,
            show_in_nav=True,
            show_in_footer=True,
            display_order=1,
            has_placeholder=True,
        )
    else:
        about_page = None

    if about_page is None:
        seed_home_camp_defaults(apps, schema_editor)
        return

    # Section 1: Who We Are (Exact AR copy from docs/content-brief.md)
    sec_who = PageSection.objects.create(
        page=about_page,
        section_key="who-we-are",
        layout_type="split_story",
        eyebrow_en="",
        eyebrow_ar="",
        heading_en="Who We Are",
        heading_ar="من نحن؟",
        body_en=(
            "Layla Farm is an agricultural, environmental, and educational space in the heart of Nuweiba, South Sinai, aiming to combine sustainable agricultural production, cultivation of medicinal and aromatic plants, superfood crops, research and development, and eco-tourism.\n\n"
            "We strive to offer a different experience connecting people with the land and nature, through agricultural production, learning by doing, exploring plants and biodiversity, and providing a space for interaction between the local community and visitors from around the world.\n\n"
            "The farm is not limited to growing crops; its activities extend to beekeeping, educational activities for children, interactive agricultural experiences, and supporting local community participation in development."
        ),
        body_ar=(
            "مزرعة ليلي هي مساحة زراعية وبيئية وتعليمية في قلب طبيعة نويبع بجنوب سيناء، تهدف إلى الجمع بين الإنتاج الزراعي المستدام، وزراعة النباتات الطبية والعطرية، ومحاصيل السوبر فود، والبحث والتطوير، والسياحة البيئية.\n\n"
            "نسعى إلى تقديم تجربة مختلفة تربط الإنسان بالأرض والطبيعة، من خلال الإنتاج الزراعي، والتعلم بالممارسة، واستكشاف النباتات والتنوع البيولوجي، وتوفير مساحة للتفاعل بين المجتمع المحلي والزوار من مختلف أنحاء العالم.\n\n"
            "ولا تقتصر المزرعة على زراعة المحاصيل، بل تمتد أنشطتها إلى تربية النحل، والأنشطة التعليمية للأطفال، والتجارب الزراعية التفاعلية، ودعم مشاركة المجتمع المحلي في التنمية."
        ),
        image_alt_en="[Placeholder] Upload farm story photo",
        image_alt_ar="[محتوى مؤقت] يُرجى رفع صورة لقصة المزرعة",
        display_order=1,
        is_published=True,
        has_placeholder=True,
    )
    SectionItem.objects.create(
        section=sec_who,
        title_en="Farm Story Video",
        title_ar="فيديو تعريفي عن المزرعة",
        subtitle_en="[Placeholder] Add a YouTube or Vimeo link from the dashboard when ready.",
        subtitle_ar="[محتوى مؤقت] أضف رابط فيديو YouTube أو Vimeo من لوحة التحكم عند جاهزيته.",
        icon_class="bi-flower1",
        display_order=1,
        is_published=True,
        has_placeholder=True,
    )

    # Section 2: Our Vision (Full-width deep green bold band)
    PageSection.objects.create(
        page=about_page,
        section_key="our-vision",
        layout_type="vision_band",
        eyebrow_en="",
        eyebrow_ar="",
        heading_en="Our Vision",
        heading_ar="رؤيتنا",
        body_en=(
            "For Layla Farm to become a distinguished model for eco-, educational, and tourist farms in Egypt—bringing together sustainable agriculture, agricultural innovation, scientific research, and local community empowerment while offering an authentic experience connecting visitors with nature and farming."
        ),
        body_ar=(
            "أن تصبح Layla Farm نموذجًا متميزًا للمزارع البيئية والتعليمية والسياحية في مصر، يجمع بين الزراعة المستدامة والابتكار الزراعي والبحث العلمي وتمكين المجتمع المحلي، ويقدم تجربة أصيلة تربط الزوار بالطبيعة والإنتاج الزراعي."
        ),
        display_order=2,
        is_published=True,
        has_placeholder=False,
    )

    # Section 3: Our Mission (Light split with real farm photo)
    PageSection.objects.create(
        page=about_page,
        section_key="our-mission",
        layout_type="mission_split",
        eyebrow_en="",
        eyebrow_ar="",
        heading_en="Our Mission",
        heading_ar="رسالتنا",
        body_en=(
            "We work to develop an integrated agricultural system built on exploring diverse plant varieties, applying sustainable farming practices, advancing local production, and spreading environmental and agricultural knowledge.\n\n"
            "We strive to create opportunities for learning, work, and community participation—especially for children, women, and the local community—while offering educational tourism experiences that make the visitor part of daily agricultural life at the farm."
        ),
        body_ar=(
            "نعمل على تطوير منظومة زراعية متكاملة تعتمد على استكشاف أصناف نباتية متنوعة، وتطبيق الممارسات الزراعية المستدامة، وتطوير الإنتاج المحلي، ونشر المعرفة البيئية والزراعية.\n\n"
            "ونسعى إلى خلق فرص للتعلم والعمل والمشاركة المجتمعية، خاصة للأطفال والنساء والمجتمع المحلي، مع تقديم تجارب سياحية تعليمية تجعل الزائر جزءًا من الحياة الزراعية داخل المزرعة."
        ),
        image_alt_en="[Placeholder] Upload mission farm photo",
        image_alt_ar="[محتوى مؤقت] يُرجى رفع صورة لقسم رسالتنا",
        display_order=3,
        is_published=True,
        has_placeholder=True,
    )

    # Section 4: Our Values (8 values from docs/content-brief.md, no numbering)
    sec_values = PageSection.objects.create(
        page=about_page,
        section_key="our-values",
        layout_type="values_rows",
        eyebrow_en="",
        eyebrow_ar="",
        heading_en="Our Values",
        heading_ar="قيمنا",
        display_order=4,
        is_published=True,
        has_placeholder=False,
    )
    values_data = [
        ("Sustainability", "الاستدامة والمحافظة على الموارد الطبيعية.", "Preserving natural resources through sustainable agricultural stewardship.", "bi-droplet-half"),
        ("Innovation", "الابتكار والتطوير الزراعي.", "Advancing agriculture through continuous development and adaptation.", "bi-lightbulb"),
        ("Research & Learning", "البحث العلمي والتعلم المستمر.", "Testing, documenting, and sharing practical ecological knowledge.", "bi-journal-richtext"),
        ("Community Empowerment", "تمكين المجتمع المحلي.", "Creating inclusive opportunities for local women, youth, and families.", "bi-people-fill"),
        ("Biodiversity", "الحفاظ على التنوع البيولوجي.", "Protecting diverse desert flora, crops, and essential pollinators.", "bi-globe-europe-africa"),
        ("Education", "التعليم بالممارسة والتجربة.", "Hands-on learning in the soil for visitors, researchers, and children.", "bi-book"),
        ("Authenticity", "الأصالة والارتباط بالطبيعة.", "Genuine connection to Nuweiba's land, heritage, and desert ecology.", "bi-tree"),
        ("Quality", "جودة الإنتاج والخدمات.", "Care and excellence across our harvests, tours, and community programs.", "bi-patch-check"),
    ]
    for idx, (t_en, t_ar, b_en, icon) in enumerate(values_data, start=1):
        SectionItem.objects.create(
            section=sec_values,
            title_en=t_en,
            title_ar=t_ar,
            subtitle_ar=t_en,
            badge_en="",
            badge_ar="",
            body_en=b_en,
            body_ar="",
            icon_class=icon,
            display_order=idx,
            is_published=True,
            has_placeholder=False,
        )

    # Section 5: Farming & R&D Pillars (Section 5 of docs/content-brief.md)
    sec_activities = PageSection.objects.create(
        page=about_page,
        section_key="farming-and-rd",
        layout_type="activity_cards",
        eyebrow_en="",
        eyebrow_ar="",
        heading_en="Sustainable Farming, Specialty Crops & R&D",
        heading_ar="مجالات عمل المزرعة: الزراعة والبحث والتطوير",
        body_en="Explore the six integrated pillars uniting desert farming, biodiversity, scientific research, and local community impact in Nuweiba.",
        body_ar="المحاور الزراعية والبحثية والمجتمعية الستة التي تشكل منظومة العمل داخل مزرعة ليلي في نويبع.",
        display_order=5,
        is_published=True,
        has_placeholder=False,
    )
    activities_data = [
        (
            "Sustainable Agriculture",
            "الزراعة المستدامة",
            "Cultivating and producing a diverse range of crops including:",
            "زراعة وإنتاج مجموعة متنوعة من المحاصيل، تشمل:",
            "Medicinal and aromatic plants.\nSuperfood crops.\nDiverse vegetables and leafy greens.\nFruit trees and date palms.\nNative and desert plants.\nCrops of economic and commercial value.",
            "النباتات الطبية والعطرية.\nمحاصيل السوبر فود (Superfoods).\nالخضروات والورقيات المتنوعة.\nالأشجار المثمرة والنخيل.\nالنباتات المحلية والصحراوية.\nالنباتات ذات القيمة الاقتصادية والتسويقية.",
            "bi-tree",
        ),
        (
            "Medicinal & Aromatic Plants",
            "النباتات الطبية والعطرية",
            "Cultivating and propagating medicinal & aromatic herbs such as:",
            "زراعة وإكثار النباتات الطبية والعطرية مثل:",
            "Rosemary.\nSage.\nWormwood (Sheeh).\nLemongrass.\nBasil varieties.\nDesert jasmine.\nWith potential to develop botanical and aromatic products in the future.",
            "الروزماري.\nالمريمية.\nالشيح.\nحشيشة الليمون.\nالريحان بأنواعه.\nالياسمين الصحراوي.\nمع إمكانية تطوير منتجات نباتية وعطرية مستقبلًا.",
            "bi-flower3",
        ),
        (
            "Superfoods & Specialty Crops",
            "السوبر فود والمحاصيل المميزة",
            "Focusing on high-nutrition, high-value specialty crops including:",
            "الاهتمام بإنتاج محاصيل ذات قيمة غذائية وتسويقية مرتفعة، مثل:",
            "Kale varieties.\nNew Zealand spinach.\nSwiss chard.\nAmaranth.\nQuinoa.\nBeetroot.\nBroccoli.\nMicrogreens.\nSpecialty leafy greens and varieties.",
            "الكيل بأنواعه.\nالسبانخ النيوزيلندية.\nالسلق السويسري.\nالأمارانث.\nالكينوا.\nالبنجر.\nالبروكلي.\nالميكروجرينز.\nالورقيات والأصناف المتخصصة.",
            "bi-stars",
        ),
        (
            "Beekeeping & Biodiversity",
            "تربية النحل والتنوع البيولوجي",
            "The farm hosts an apiary and beehives, highlighting:",
            "تضم المزرعة منحلًا وخلايا نحل، وتهتم بإبراز:",
            "Beekeeping and honey production.\nImportance of bees in plant pollination.\nRole of pollinators in ecological balance.\nBiodiversity awareness.\nEducational experiences connected to the world of bees.",
            "تربية النحل وإنتاج العسل.\nأهمية النحل في تلقيح النباتات.\nدور الملقحات في التوازن البيئي.\nالتوعية بالتنوع البيولوجي.\nالتجارب التعليمية المرتبطة بعالم النحل.",
            "bi-hexagon",
        ),
        (
            "Research & Development",
            "البحث والتطوير",
            "R&D is one of the farm's core pillars, conducted through:",
            "يمثل البحث والتطوير أحد المحاور الرئيسية للمزرعة، من خلال:",
            "Testing new plant varieties.\nStudying plant adaptability to Nuweiba's environmental conditions.\nMonitoring crop productivity and quality.\nDeveloping cultivation and irrigation methods.\nDocumenting agricultural trials and results.\nCollaborating with researchers, scientific bodies, and educational institutions.",
            "تجربة أصناف نباتية جديدة.\nدراسة مدى ملاءمة النباتات للظروف البيئية في نويبع.\nمتابعة الإنتاجية وجودة المحاصيل.\nتطوير أساليب الزراعة والري.\nتوثيق التجارب والنتائج الزراعية.\nالتعاون مع الباحثين والجهات العلمية والمؤسسات التعليمية.",
            "bi-journal-richtext",
        ),
        (
            "Community Development",
            "تنمية المجتمع المحلي",
            "Building a shared space with the local community through:",
            "نسعى إلى خلق مساحة للتفاعل مع المجتمع المحلي من خلال:",
            "Educational activities for children.\nInvolving the local community in farming and environmental activities.\nSupporting women's participation in productive activities.\nTraining in agricultural skills.\nSpreading awareness of sustainability and environmental protection.",
            "أنشطة تعليمية للأطفال.\nإشراك المجتمع المحلي في الأنشطة الزراعية والبيئية.\nدعم مشاركة النساء في الأنشطة الإنتاجية.\nالتدريب على المهارات الزراعية.\nنشر الوعي بالاستدامة والمحافظة على البيئة.",
            "bi-people-fill",
        ),
    ]
    for idx, (t_en, t_ar, s_en, s_ar, b_en, b_ar, icon) in enumerate(activities_data, start=1):
        has_real_photo_slot = t_en == "Medicinal & Aromatic Plants"
        SectionItem.objects.create(
            section=sec_activities,
            title_en=t_en,
            title_ar=t_ar,
            subtitle_en=s_en,
            subtitle_ar=s_ar,
            body_en=b_en,
            body_ar=b_ar,
            icon_class=icon,
            image_alt_en="" if has_real_photo_slot else f"[Placeholder] Upload a real photo for {t_en}",
            image_alt_ar="" if has_real_photo_slot else f"[محتوى مؤقت] يُرجى رفع صورة حقيقية لقسم {t_ar}",
            display_order=idx,
            is_published=True,
            has_placeholder=not has_real_photo_slot,
        )

    # Section 5: CTA Band linking directly to the existing organic Shop
    PageSection.objects.create(
        page=about_page,
        section_key="about-cta",
        layout_type="cta_band",
        eyebrow_en="Nuweiba Harvest",
        eyebrow_ar="خيرات نويبع",
        heading_en="Discover Our Organic Harvests",
        heading_ar="استكشف منتجات المزرعة العضوية",
        body_en="Browse fresh organic produce and herbs grown in Nuweiba, delivered with Cash on Delivery and direct WhatsApp confirmation.",
        body_ar="تصفح منتجاتنا الزراعية والطبية والعطرية الطازجة من نويبع مع الدفع عند الاستلام والتواصل المباشر عبر واتساب.",
        cta_label_en="Explore the Shop",
        cta_label_ar="تصفح المتجر",
        cta_url="/shop/",
        display_order=6,
        is_published=True,
        has_placeholder=False,
    )

    seed_home_camp_defaults(apps, schema_editor)


def seed_home_camp_defaults(apps, schema_editor=None):
    """
    Create the CMS-editable Homepage 'Farm Camp for Volunteers' section ONLY when absent.
    Never overwrites content or visibility flags changed in the dashboard.
    """
    CmsPage = apps.get_model("core", "CmsPage")
    PageSection = apps.get_model("core", "PageSection")
    SectionItem = apps.get_model("core", "SectionItem")

    home_page, _ = CmsPage.objects.get_or_create(
        slug="home",
        defaults={
            "title_en": "Homepage Sections",
            "title_ar": "أقسام الصفحة الرئيسية",
            "eyebrow_en": "Layla Farm · Nuweiba",
            "eyebrow_ar": "مزرعة ليلى · نويبع",
            "subtitle_en": "Editable and hideable homepage showcase blocks.",
            "subtitle_ar": "أقسام الصفحة الرئيسية القابلة للتعديل أو الإخفاء من لوحة التحكم.",
            "is_published": True,
            "show_in_nav": False,
            "show_in_footer": False,
            "display_order": 0,
            "has_placeholder": True,
        },
    )

    if PageSection.objects.filter(page=home_page, section_key="farm-camp-volunteers").exists():
        return

    camp_section = PageSection.objects.create(
        page=home_page,
        section_key="farm-camp-volunteers",
        layout_type="split_story",
        eyebrow_en="Farm Camp for Volunteers",
        eyebrow_ar="Farm Camp for Volunteers",
        heading_en="Volunteer With Us",
        heading_ar="تطوّع معنا",
        body_en=(
            "Learn and grow with us on our farm\n\n"
            "Stay on Layla Farm. Join our volunteer camp inside the farm in Nuweiba, "
            "learn organic growing, and be part of our community."
        ),
        body_ar=(
            "تعلّم وانمُ معنا في مزرعتنا\n\n"
            "أقِم في مزرعة ليلى. انضم إلى معسكر المتطوعين داخل المزرعة في نويبع، "
            "وتعلّم الزراعة العضوية، وكن جزءًا من مجتمعنا."
        ),
        cta_label_en="Book Now",
        cta_label_ar="احجز الآن",
        cta_url="",
        display_order=1,
        is_published=True,
        has_placeholder=True,
    )

    programs = [
        (
            "2 Hours",
            "ساعتان",
            "[Placeholder] Short farm session",
            "[محتوى مؤقت] جلسة تطوع قصيرة",
            "[Placeholder] Exact schedule, hands-on tasks, and what to bring will be added here.",
            "[محتوى مؤقت] سيتم إضافة تفاصيل البرنامج والمهام والمواعيد هنا.",
            "bi-clock",
        ),
        (
            "1 Day",
            "يوم واحد",
            "[Placeholder] Full-day farm immersion",
            "[محتوى مؤقت] يوم تطوعي كامل في المزرعة",
            "[Placeholder] Daily farming activities, breaks, and timing details will be added here.",
            "[محتوى مؤقت] سيتم إضافة تفاصيل الأنشطة اليومية وأوقات الراحة والمواعيد هنا.",
            "bi-sun",
        ),
        (
            "1 Week",
            "أسبوع واحد",
            "[Placeholder] Volunteer camp stay",
            "[محتوى مؤقت] إقامة في معسكر المزرعة",
            "[Placeholder] Camp stay details, weekly schedule, and requirements will be added here.",
            "[محتوى مؤقت] سيتم إضافة تفاصيل الإقامة والبرنامج الأسبوعي والشروط هنا.",
            "bi-calendar-week",
        ),
    ]
    for idx, (t_en, t_ar, s_en, s_ar, b_en, b_ar, icon) in enumerate(programs, start=1):
        SectionItem.objects.create(
            section=camp_section,
            title_en=t_en,
            title_ar=t_ar,
            subtitle_en=s_en,
            subtitle_ar=s_ar,
            body_en=b_en,
            body_ar=b_ar,
            icon_class=icon,
            display_order=idx,
            is_published=True,
            has_placeholder=True,
        )
