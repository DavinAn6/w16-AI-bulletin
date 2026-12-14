from jsonschema import Draft202012Validator

from app import posts
from app.errors import ValidationError
from app.mcp.schemas import DATA, INPUTS
from app.validators import clean_tags


def validate_input(name, arguments):
    if not Draft202012Validator(INPUTS[name]).is_valid(arguments):
        raise ValidationError('도구 입력 스키마를 확인해 주세요.')


def post_id_args(post_id):
    posts.object_id(post_id)
    return {'post_id': post_id}


def tag_args(**args):
    args['title'] = posts.text_field(args, 'title', 200)
    args['body'] = posts.text_field(args, 'body', 20000)
    args['existing_tags'] = clean_tags(args.get('existing_tags', []))
    return args


def validate_output(name, data):
    Draft202012Validator(DATA[name]).validate(data)
