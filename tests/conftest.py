def pytest_addoption(parser):
    parser.addoption('--atlas', action='store_true', default=False, help='실제 Atlas 임시 DB에서 통합 검증')
    parser.addoption('--live-ai', action='store_true', default=False, help='유료 OpenAI 및 Atlas Day 2 통합 검증')
