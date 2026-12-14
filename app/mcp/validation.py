from jsonschema import Draft202012Validator

from app import board_tools, posts
from app.errors import ValidationError
from app.mcp.schemas import DATA, INPUTS
from app.validators import clean_tags


def validate(name, arguments):
    if name not in INPUTS:
        raise ValidationError('등록되지 않은 도구입니다.')
    if not Draft202012Validator(INPUTS[name]).is_valid(arguments):
        raise ValidationError('도구 입력 스키마를 확인해 주세요.')
    args = dict(arguments)
    if name == 'search_posts':
        return board_tools.validate_search(**args)
    if name in ('get_post', 'summarize_thread'):
        posts.object_id(args['post_id'])
    if name == 'suggest_tags':
        args['title'] = posts.text_field(args, 'title', 200)
        args['body'] = posts.text_field(args, 'body', 20000)
        args['existing_tags'] = clean_tags(args.get('existing_tags', []))
    return args


def validate_output(name, data):
    Draft202012Validator(DATA[name]).validate(data)
