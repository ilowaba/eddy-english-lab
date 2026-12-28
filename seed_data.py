"""Default 5-day English curriculum for Eddy's English Lab.

Each day has 5–6 core words and 4 sentences. Every sentence carries all the
data the three learning steps need:

* ``sentence``       – the full English sentence
* ``korean``         – natural Korean translation
* ``structure_hint`` – word-order hint whose parts are joined with `` + ``
                       (one part per word block, so the builder can say which
                       role belongs in which position)
* ``grammar_point``  – a one-line structure explanation an 11-year-old understands
* ``chunks``         – reading chunks in English order with direct Korean meaning
* ``word_blocks``    – blocks (in the correct order) for the sentence builder;
                       joining them with spaces gives back ``sentence``
"""

SEED_DAYS = [
    {
        "day_number": 1,
        "emoji": "🌅",
        "title": "나의 하루",
        "subtitle": "My Day",
        "description": "아침에 일어나서 자기 전까지! 하루 일과를 영어로 말해 봐요.",
        "words": [
            {
                "en": "usually",
                "ko": "보통, 대개",
                "example": "I usually walk to school.",
                "example_ko": "나는 보통 걸어서 학교에 간다.",
            },
            {
                "en": "breakfast",
                "ko": "아침 식사",
                "example": "I eat cereal for breakfast.",
                "example_ko": "나는 아침으로 시리얼을 먹는다.",
            },
            {
                "en": "brush",
                "ko": "(이를) 닦다",
                "example": "I brush my teeth every morning.",
                "example_ko": "나는 매일 아침 이를 닦는다.",
            },
            {
                "en": "homework",
                "ko": "숙제",
                "example": "I do my homework in my room.",
                "example_ko": "나는 내 방에서 숙제를 한다.",
            },
            {
                "en": "shower",
                "ko": "샤워",
                "example": "I take a shower after soccer practice.",
                "example_ko": "나는 축구 연습 후에 샤워를 한다.",
            },
            {
                "en": "always",
                "ko": "항상, 언제나",
                "example": "My dog is always happy.",
                "example_ko": "우리 개는 항상 행복하다.",
            },
        ],
        "sentences": [
            {
                "sentence": "I usually wake up at seven every morning.",
                "korean": "나는 매일 아침 7시에 보통 일어난다.",
                "structure_hint": "누가(주어) + 얼마나 자주 + 무엇을 한다(동사) + 몇 시에 + 언제",
                "grammar_point": "영어는 '누가 → 얼마나 자주 → 어떻게 한다 → 몇 시에 → 언제' 순서로 말해요. 'at'은 시각 앞에 써요.",
                "chunks": [
                    {"en": "I usually", "ko": "나는 보통"},
                    {"en": "wake up", "ko": "일어난다"},
                    {"en": "at seven", "ko": "7시에"},
                    {"en": "every morning.", "ko": "매일 아침"},
                ],
                "word_blocks": ["I", "usually", "wake up", "at seven", "every morning."],
            },
            {
                "sentence": "I always brush my teeth before bed.",
                "korean": "나는 자기 전에 항상 이를 닦는다.",
                "structure_hint": "누가(주어) + 얼마나 자주 + 무엇을 한다(동사) + 무엇을(목적어) + 언제",
                "grammar_point": "빈도를 나타내는 always(항상)는 주어 바로 뒤, 동사 앞에 와요. 'before bed'는 '자기 전에'라는 뜻이에요.",
                "chunks": [
                    {"en": "I always", "ko": "나는 항상"},
                    {"en": "brush my teeth", "ko": "이를 닦는다"},
                    {"en": "before bed.", "ko": "자기 전에"},
                ],
                "word_blocks": ["I", "always", "brush", "my teeth", "before bed."],
            },
            {
                "sentence": "I do my homework after school.",
                "korean": "나는 방과 후에 숙제를 한다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 무엇을(목적어) + 언제",
                "grammar_point": "'after school'처럼 '전치사 + 명사' 덩어리는 문장 끝에 와서 '언제'를 알려 줘요.",
                "chunks": [
                    {"en": "I do", "ko": "나는 한다"},
                    {"en": "my homework", "ko": "숙제를"},
                    {"en": "after school.", "ko": "방과 후에"},
                ],
                "word_blocks": ["I", "do", "my homework", "after school."],
            },
            {
                "sentence": "I take a shower every evening.",
                "korean": "나는 매일 저녁 샤워를 한다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 무엇을(목적어) + 언제",
                "grammar_point": "한국말은 '샤워를 하다'지만 영어는 'take a shower'라고 해요. 'every'는 '매~'라는 뜻이에요.",
                "chunks": [
                    {"en": "I take", "ko": "나는 한다"},
                    {"en": "a shower", "ko": "샤워를"},
                    {"en": "every evening.", "ko": "매일 저녁"},
                ],
                "word_blocks": ["I", "take", "a shower", "every evening."],
            },
        ],
    },
    {
        "day_number": 2,
        "emoji": "🏫",
        "title": "학교생활",
        "subtitle": "School Life",
        "description": "교실, 과목, 도서관… 학교에서 쓰는 영어 표현을 배워요.",
        "words": [
            {
                "en": "classroom",
                "ko": "교실",
                "example": "Our classroom is on the second floor.",
                "example_ko": "우리 교실은 2층에 있다.",
            },
            {
                "en": "subject",
                "ko": "과목",
                "example": "Math is my hardest subject.",
                "example_ko": "수학은 내게 가장 어려운 과목이다.",
            },
            {
                "en": "favorite",
                "ko": "가장 좋아하는",
                "example": "Blue is my favorite color.",
                "example_ko": "파란색은 내가 가장 좋아하는 색이다.",
            },
            {
                "en": "library",
                "ko": "도서관",
                "example": "The library is quiet and clean.",
                "example_ko": "도서관은 조용하고 깨끗하다.",
            },
            {
                "en": "borrow",
                "ko": "빌리다",
                "example": "Can I borrow your pencil?",
                "example_ko": "네 연필 좀 빌릴 수 있을까?",
            },
            {
                "en": "together",
                "ko": "함께, 같이",
                "example": "Let's eat lunch together.",
                "example_ko": "함께 점심을 먹자.",
            },
        ],
        "sentences": [
            {
                "sentence": "My favorite subject is science.",
                "korean": "내가 가장 좋아하는 과목은 과학이다.",
                "structure_hint": "무엇이(주어) + 이다(동사) + 무엇(보어)",
                "grammar_point": "영어는 '무엇이 → 이다(is) → 무엇' 순서예요. 한국말과 달리 '이다'가 중간에 와요.",
                "chunks": [
                    {"en": "My favorite subject", "ko": "내가 가장 좋아하는 과목은"},
                    {"en": "is", "ko": "이다"},
                    {"en": "science.", "ko": "과학"},
                ],
                "word_blocks": ["My favorite subject", "is", "science."],
            },
            {
                "sentence": "We have lunch together in the cafeteria.",
                "korean": "우리는 식당에서 함께 점심을 먹는다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 어떻게 + 어디에서",
                "grammar_point": "'in the cafeteria'처럼 '어디에서'는 보통 문장 끝에 와요. 'have lunch'는 '점심을 먹다'라는 덩어리예요.",
                "chunks": [
                    {"en": "We have lunch", "ko": "우리는 점심을 먹는다"},
                    {"en": "together", "ko": "함께"},
                    {"en": "in the cafeteria.", "ko": "식당에서"},
                ],
                "word_blocks": ["We", "have lunch", "together", "in the cafeteria."],
            },
            {
                "sentence": "I borrow two books from the library every week.",
                "korean": "나는 매주 도서관에서 책 두 권을 빌린다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 무엇을(목적어) + 어디에서 + 언제",
                "grammar_point": "영어는 '동사 → 무엇을 → 어디서 → 언제' 순서로 뒤로 붙여요. 한국말과 순서가 달라요!",
                "chunks": [
                    {"en": "I borrow", "ko": "나는 빌린다"},
                    {"en": "two books", "ko": "책 두 권을"},
                    {"en": "from the library", "ko": "도서관에서"},
                    {"en": "every week.", "ko": "매주"},
                ],
                "word_blocks": ["I", "borrow", "two books", "from the library", "every week."],
            },
            {
                "sentence": "My classroom is next to the school library.",
                "korean": "우리 교실은 학교 도서관 바로 옆에 있다.",
                "structure_hint": "무엇이(주어) + 이다(동사) + 어디에(전치사) + 무엇(보어)",
                "grammar_point": "'next to'는 '바로 옆에'라는 뜻이에요. 'is next to ~'를 '~ 옆에 있다'로 통째로 기억해요.",
                "chunks": [
                    {"en": "My classroom", "ko": "우리 교실은"},
                    {"en": "is", "ko": "있다"},
                    {"en": "next to", "ko": "바로 옆에"},
                    {"en": "the school library.", "ko": "학교 도서관"},
                ],
                "word_blocks": ["My classroom", "is", "next to", "the school library."],
            },
        ],
    },
    {
        "day_number": 3,
        "emoji": "⚽",
        "title": "취미와 놀이",
        "subtitle": "Hobbies & Fun",
        "description": "축구, 피아노, 그림 그리기! 내가 좋아하는 것을 영어로 말해요.",
        "words": [
            {
                "en": "hobby",
                "ko": "취미",
                "example": "My hobby is making Lego robots.",
                "example_ko": "내 취미는 레고 로봇을 만드는 것이다.",
            },
            {
                "en": "practice",
                "ko": "연습하다",
                "example": "I practice basketball after school.",
                "example_ko": "나는 방과 후에 농구를 연습한다.",
            },
            {
                "en": "weekend",
                "ko": "주말",
                "example": "We go hiking on the weekend.",
                "example_ko": "우리는 주말에 등산을 간다.",
            },
            {
                "en": "draw",
                "ko": "(그림을) 그리다",
                "example": "I like to draw animals.",
                "example_ko": "나는 동물 그리기를 좋아한다.",
            },
            {
                "en": "soccer",
                "ko": "축구",
                "example": "Let's play soccer in the park.",
                "example_ko": "공원에서 축구를 하자.",
            },
            {
                "en": "interesting",
                "ko": "재미있는, 흥미로운",
                "example": "This book is very interesting.",
                "example_ko": "이 책은 아주 흥미롭다.",
            },
        ],
        "sentences": [
            {
                "sentence": "I play soccer with my friends on weekends.",
                "korean": "나는 주말마다 친구들과 축구를 한다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 누구와 + 언제",
                "grammar_point": "'with'는 '~와 함께'라는 뜻이에요. 영어는 '축구를 한다 → 친구들과 → 주말에' 순서로 말해요.",
                "chunks": [
                    {"en": "I play soccer", "ko": "나는 축구를 한다"},
                    {"en": "with my friends", "ko": "친구들과"},
                    {"en": "on weekends.", "ko": "주말마다"},
                ],
                "word_blocks": ["I", "play soccer", "with my friends", "on weekends."],
            },
            {
                "sentence": "My hobby is drawing cartoon characters.",
                "korean": "내 취미는 만화 캐릭터를 그리는 것이다.",
                "structure_hint": "무엇이(주어) + 이다(동사) + ~하는 것(동명사) + 무엇을(목적어)",
                "grammar_point": "동사에 -ing를 붙이면 '~하는 것'이라는 이름이 돼요. 'drawing'은 '그리는 것'이에요.",
                "chunks": [
                    {"en": "My hobby", "ko": "내 취미는"},
                    {"en": "is", "ko": "이다"},
                    {"en": "drawing", "ko": "그리는 것"},
                    {"en": "cartoon characters.", "ko": "만화 캐릭터를"},
                ],
                "word_blocks": ["My hobby", "is", "drawing", "cartoon characters."],
            },
            {
                "sentence": "I practice the piano for an hour every day.",
                "korean": "나는 매일 한 시간 동안 피아노를 연습한다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 무엇을(목적어) + 얼마나 오래 + 언제",
                "grammar_point": "'for an hour'는 '한 시간 동안'이에요. 'for + 시간'은 기간을 나타내요.",
                "chunks": [
                    {"en": "I practice the piano", "ko": "나는 피아노를 연습한다"},
                    {"en": "for an hour", "ko": "한 시간 동안"},
                    {"en": "every day.", "ko": "매일"},
                ],
                "word_blocks": ["I", "practice", "the piano", "for an hour", "every day."],
            },
            {
                "sentence": "This game is really interesting and fun.",
                "korean": "이 게임은 정말 재미있고 흥미롭다.",
                "structure_hint": "무엇이(주어) + 이다(동사) + 얼마나 + 어떤(형용사)",
                "grammar_point": "'really'는 '정말'이라는 뜻으로, 형용사 앞에서 '얼마나'를 알려 줘요.",
                "chunks": [
                    {"en": "This game", "ko": "이 게임은"},
                    {"en": "is", "ko": "이다"},
                    {"en": "really", "ko": "정말"},
                    {"en": "interesting and fun.", "ko": "재미있고 흥미로운"},
                ],
                "word_blocks": ["This game", "is", "really", "interesting and fun."],
            },
        ],
    },
    {
        "day_number": 4,
        "emoji": "👨‍👩‍👧‍👦",
        "title": "우리 가족",
        "subtitle": "My Family",
        "description": "엄마, 아빠, 형제자매, 조부모님과 함께 쓰는 말을 배워요.",
        "words": [
            {
                "en": "family",
                "ko": "가족",
                "example": "My family has four people.",
                "example_ko": "우리 가족은 네 명이다.",
            },
            {
                "en": "older",
                "ko": "나이가 더 많은",
                "example": "My older brother is in middle school.",
                "example_ko": "우리 형은 중학교에 다닌다.",
            },
            {
                "en": "kind",
                "ko": "친절한, 다정한",
                "example": "Our teacher is kind and funny.",
                "example_ko": "우리 선생님은 친절하고 재미있다.",
            },
            {
                "en": "cook",
                "ko": "요리하다",
                "example": "My dad can cook very well.",
                "example_ko": "우리 아빠는 요리를 아주 잘하신다.",
            },
            {
                "en": "visit",
                "ko": "방문하다, 찾아가다",
                "example": "We visit our aunt on Sunday.",
                "example_ko": "우리는 일요일에 이모 댁에 간다.",
            },
            {
                "en": "grandparents",
                "ko": "조부모님, 할머니와 할아버지",
                "example": "I love my grandparents.",
                "example_ko": "나는 조부모님을 사랑한다.",
            },
        ],
        "sentences": [
            {
                "sentence": "My mom cooks delicious dinner every night.",
                "korean": "우리 엄마는 매일 밤 맛있는 저녁을 요리한다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 어떤 무엇을(목적어) + 언제",
                "grammar_point": "영어에서 '어떤(맛있는)'은 '무엇(dinner)'보다 앞에 와요. 한국말과 반대예요!",
                "chunks": [
                    {"en": "My mom", "ko": "우리 엄마는"},
                    {"en": "cooks", "ko": "요리한다"},
                    {"en": "delicious dinner", "ko": "맛있는 저녁을"},
                    {"en": "every night.", "ko": "매일 밤"},
                ],
                "word_blocks": ["My mom", "cooks", "delicious dinner", "every night."],
            },
            {
                "sentence": "I visit my grandparents with my family on holidays.",
                "korean": "나는 명절에 가족과 함께 조부모님 댁에 간다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 누구를(목적어) + 누구와 + 언제",
                "grammar_point": "'on holidays'는 '명절에'라는 뜻이에요. 명절·요일·날짜 앞에는 'on'을 써요.",
                "chunks": [
                    {"en": "I visit", "ko": "나는 찾아간다"},
                    {"en": "my grandparents", "ko": "조부모님을"},
                    {"en": "with my family", "ko": "가족과 함께"},
                    {"en": "on holidays.", "ko": "명절에"},
                ],
                "word_blocks": ["I", "visit", "my grandparents", "with my family", "on holidays."],
            },
            {
                "sentence": "My older sister is very kind to me.",
                "korean": "우리 언니는 나에게 아주 친절하다.",
                "structure_hint": "누가(주어) + 이다(동사) + 얼마나 어떤(형용사) + 누구에게",
                "grammar_point": "'be kind to ~'는 '~에게 친절하다'라는 뜻이에요. 'to me'를 붙여 '나에게'를 만들어요.",
                "chunks": [
                    {"en": "My older sister", "ko": "우리 언니는"},
                    {"en": "is", "ko": "이다"},
                    {"en": "very kind", "ko": "아주 친절한"},
                    {"en": "to me.", "ko": "나에게"},
                ],
                "word_blocks": ["My older sister", "is", "very kind", "to me."],
            },
            {
                "sentence": "We watch a movie together every Friday night.",
                "korean": "우리는 매주 금요일 밤에 함께 영화를 본다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 어떻게 + 언제",
                "grammar_point": "'watch a movie'는 '영화를 보다'라는 덩어리예요. 'together'는 '함께'라는 뜻이에요.",
                "chunks": [
                    {"en": "We watch a movie", "ko": "우리는 영화를 본다"},
                    {"en": "together", "ko": "함께"},
                    {"en": "every Friday night.", "ko": "매주 금요일 밤에"},
                ],
                "word_blocks": ["We", "watch a movie", "together", "every Friday night."],
            },
        ],
    },
    {
        "day_number": 5,
        "emoji": "🍔",
        "title": "맛있는 음식",
        "subtitle": "Yummy Food",
        "description": "배고플 때! 식당에서 주문하고 맛을 표현하는 말을 배워요.",
        "words": [
            {
                "en": "delicious",
                "ko": "맛있는",
                "example": "This pizza is really delicious.",
                "example_ko": "이 피자는 정말 맛있다.",
            },
            {
                "en": "hungry",
                "ko": "배고픈",
                "example": "I am hungry after school.",
                "example_ko": "나는 방과 후에 배고프다.",
            },
            {
                "en": "order",
                "ko": "주문하다",
                "example": "Let's order some chicken.",
                "example_ko": "치킨 좀 주문하자.",
            },
            {
                "en": "menu",
                "ko": "메뉴",
                "example": "Can I have the menu, please?",
                "example_ko": "메뉴 좀 주시겠어요?",
            },
            {
                "en": "spicy",
                "ko": "매운",
                "example": "This soup is too spicy for me.",
                "example_ko": "이 수프는 나에게 너무 맵다.",
            },
            {
                "en": "thirsty",
                "ko": "목마른",
                "example": "I feel thirsty after running.",
                "example_ko": "나는 달린 후에 목이 마르다.",
            },
        ],
        "sentences": [
            {
                "sentence": "I am hungry, so I want a big sandwich.",
                "korean": "나는 배고파서 큰 샌드위치를 먹고 싶다.",
                "structure_hint": "이유(배고프다) + 그래서(so) + 누가 원한다(동사) + 무엇을(목적어)",
                "grammar_point": "'so'는 '그래서'라는 뜻으로 두 문장을 이어 줘요. 'want + 무엇'은 '무엇을 원한다'예요.",
                "chunks": [
                    {"en": "I am hungry,", "ko": "나는 배고프다"},
                    {"en": "so", "ko": "그래서"},
                    {"en": "I want", "ko": "나는 원한다"},
                    {"en": "a big sandwich.", "ko": "큰 샌드위치를"},
                ],
                "word_blocks": ["I am hungry,", "so", "I want", "a big sandwich."],
            },
            {
                "sentence": "My dad orders spicy noodles at the restaurant.",
                "korean": "우리 아빠는 식당에서 매운 국수를 주문한다.",
                "structure_hint": "누가(주어) + 무엇을 한다(동사) + 어떤 무엇을(목적어) + 어디에서",
                "grammar_point": "주어가 he, she, 아빠처럼 한 명이면 동사 뒤에 -s를 붙여요: order → orders.",
                "chunks": [
                    {"en": "My dad", "ko": "우리 아빠는"},
                    {"en": "orders", "ko": "주문한다"},
                    {"en": "spicy noodles", "ko": "매운 국수를"},
                    {"en": "at the restaurant.", "ko": "식당에서"},
                ],
                "word_blocks": ["My dad", "orders", "spicy noodles", "at the restaurant."],
            },
            {
                "sentence": "Can I see the menu, please?",
                "korean": "메뉴 좀 볼 수 있을까요?",
                "structure_hint": "내가 할 수 있을까(Can I) + 보다(see) + 메뉴를(the menu) + 부탁해요(please)",
                "grammar_point": "영어 질문은 'Can I ~?'로 시작해요. 'Can I see ~?'는 '~ 볼 수 있을까요?'라는 공손한 말이에요.",
                "chunks": [
                    {"en": "Can I", "ko": "내가 할 수 있을까"},
                    {"en": "see", "ko": "보다"},
                    {"en": "the menu,", "ko": "메뉴를"},
                    {"en": "please?", "ko": "부탁해요"},
                ],
                "word_blocks": ["Can I", "see", "the menu,", "please?"],
            },
            {
                "sentence": "I am thirsty, so I drink cold water.",
                "korean": "나는 목이 말라서 차가운 물을 마신다.",
                "structure_hint": "이유(목마르다) + 그래서(so) + 누가 마신다(동사) + 어떤 무엇을(목적어)",
                "grammar_point": "'so'로 이유와 결과를 한 문장으로 이어요. 'drink'는 '마시다'라는 뜻이에요.",
                "chunks": [
                    {"en": "I am thirsty,", "ko": "나는 목마르다"},
                    {"en": "so", "ko": "그래서"},
                    {"en": "I drink", "ko": "나는 마신다"},
                    {"en": "cold water.", "ko": "차가운 물을"},
                ],
                "word_blocks": ["I am thirsty,", "so", "I drink", "cold water."],
            },
        ],
    },
]
