from weakref import finalize

from flask import Flask, jsonify, render_template
from pymongo.errors import PyMongoError
from werkzeug.exceptions import HTTPException

from app.errors import ValidationError, PostNotFoundError


def create_app(config=None, *, database=None, ai=None):
    from app.services import Services

    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 128 * 1024
    if config:
        app.config.update(config)
    app.config.setdefault('AI_ENABLED', not app.testing or ai is not None)
    services = Services(database=database, ai=ai)
    services.database()  # Flask는 앱 시작 시 DB 설정을 확인한다.
    app.extensions['services'] = services
    finalize(app, services.close)

    from app.llm import AIError

    @app.errorhandler(AIError)
    def ai_error(error):
        return jsonify(error={'code': error.status, 'message': str(error)}), error.status

    from app.routes import api
    app.register_blueprint(api)

    @app.get('/')
    def index():
        return render_template('index.html')

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error={'code': error.code, 'message': error.description}), error.code

    @app.errorhandler(ValidationError)
    def validation_error(error):
        return jsonify(error={'code': 400, 'message': str(error)}), 400

    @app.errorhandler(PostNotFoundError)
    def post_not_found(error):
        return jsonify(error={'code': 404, 'message': str(error)}), 404

    @app.errorhandler(PyMongoError)
    def database_error(error):
        # 드라이버 오류 메시지에는 접속 주소가 포함될 수 있다.
        app.logger.warning('MongoDB request failed: %s', type(error).__name__)
        return jsonify(error={'code': 503, 'message': '데이터베이스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.'}), 503

    return app
