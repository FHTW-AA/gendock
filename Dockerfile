FROM mambaorg/micromamba:1.5.10

# AutoDock Vina has no prebuilt pip wheel for every platform (on arm64 pip
# falls back to the sdist, which needs Boost and SWIG). conda-forge ships
# binary builds for x86_64 and aarch64, so Vina comes from there.
# Open Babel does the file format conversions. AutoDock Vina needs PDBQT,
# which nothing else writes, so this is not optional.
RUN micromamba install -y -n base -c conda-forge \
        python=3.12 \
        vina=1.2.5 \
        openbabel \
        curl \
    && micromamba clean --all --yes

# Activate the base env for the RUN steps below.
ARG MAMBA_DOCKERFILE_ACTIVATE=1

# `docker compose exec` skips the entrypoint that would activate the env, so
# put the env on PATH too. Without this, `exec gendock python` is not found.
ENV PATH=/opt/conda/bin:$PATH

WORKDIR /app

COPY --chown=$MAMBA_USER:$MAMBA_USER requirements.txt .
# vina is already installed from conda-forge; install everything else with pip.
RUN grep -viE '^vina([=<>!~ ]|$)' requirements.txt > /tmp/requirements-pip.txt \
    && pip install --no-cache-dir -r /tmp/requirements-pip.txt \
    && python -c "import vina, rdkit; print('vina', vina.__version__)" \
    && obabel -V

COPY --chown=$MAMBA_USER:$MAMBA_USER . .

CMD ["python", "-m", "services.trigger.trigger"]
