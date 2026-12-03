import sys, os, re
sys.path.insert(0, '.')
from web.app import create_app
app = create_app()
with app.test_client() as c:
    with c.session_transaction() as sess:
        sess['username'] = 'student1'
        sess['role'] = 'Student'
    r = c.get('/student/counselors')
    html = r.data.decode('utf-8', errors='ignore')

    print('Status:', r.status_code)

    # Find all occurrences of nav-human-counselor in the rendered HTML
    idx = html.find('nav-human-counselor')
    if idx >= 0:
        snippet = html[max(0,idx-100):idx+200]
        print('nav-human-counselor snippet:', snippet)
    else:
        print('nav-human-counselor NOT FOUND in rendered HTML')

    # Check for link.href rewrite
    if 'link.href' in html:
        print('WARNING: link.href rewrite still present in rendered page')
    else:
        print('OK: No link.href rewrite in rendered page')

    # Check for /student/counselors link
    if '/student/counselors' in html:
        print('OK: /student/counselors present in rendered page')
    else:
        print('WARNING: /student/counselors NOT in rendered page')

    # Check for human_chat override
    if 'human_chat' in html:
        count = html.count('human_chat')
        print(f'human_chat appears {count} times (expected: in Open Chat buttons only)')

    if 'Request Counseling' in html:
        print('OK: Request Counseling buttons found')
