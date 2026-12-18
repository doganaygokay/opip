# Test image for the collection playbook: ansible-core and pytest, pinned with hashes.
FROM python:3.13.18-slim-trixie
COPY tests/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --root-user-action=ignore --require-hashes -r /tmp/requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1 ANSIBLE_NOCOLOR=1 ANSIBLE_LOCAL_TEMP=/tmp/ansible ANSIBLE_HOME=/tmp/ansible
WORKDIR /ansible
COPY . .
USER 10001:0
CMD ["pytest", "-q", "-p", "no:cacheprovider", "tests"]
