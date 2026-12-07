# Disposable installation candidate only. No trading code, data, host socket, or model keys.
FROM python:3.11-bookworm AS wheel_verified
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INPUT=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /build
COPY requirements-root.txt .
RUN python -m venv /opt/rdagent && \
    /opt/rdagent/bin/python -m pip --isolated download --index-url https://pypi.org/simple --no-deps --only-binary=:all: --require-hashes -r requirements-root.txt -d /build/wheels && \
    /opt/rdagent/bin/python -m pip --isolated install --no-index --no-deps --require-hashes --find-links=/build/wheels -r requirements-root.txt && \
    sha256sum /build/wheels/rdagent-1.0.0-py3-none-any.whl
RUN --network=none /opt/rdagent/bin/python -c "from importlib.metadata import distribution; d=distribution('rdagent'); assert d.version=='1.0.0'; assert any(e.name=='rdagent' and e.group=='console_scripts' for e in d.entry_points); print('RDAGENT_ROOT_WHEEL_VERIFIED',d.version)"
FROM wheel_verified AS dependency_candidate
# Transitive dependencies are an exploratory resolution, NOT a reviewed lock.
# No source from the trading repository is in this build context.
RUN /opt/rdagent/bin/python -m pip --isolated install --index-url https://pypi.org/simple --report /build/install-report.json /build/wheels/rdagent-1.0.0-py3-none-any.whl && \
    /opt/rdagent/bin/python -m pip check && \
    /opt/rdagent/bin/python -m pip freeze --all > /build/resolved.txt
RUN useradd --uid 10031 --create-home researcher && mkdir /scratch && chown researcher:researcher /scratch
ENV PATH="/opt/rdagent/bin:${PATH}" HOME=/scratch XDG_CACHE_HOME=/scratch/cache
WORKDIR /scratch
USER researcher
ENTRYPOINT ["/opt/rdagent/bin/python"]
