FROM condaforge/mambaforge:24.9.2-0

# Create a non-root user named rwddt with overrideable UID/GID (idempotent)
ARG NB_UID=1000
ARG NB_GID=1000
RUN groupadd -g ${NB_GID} rwddt 2>/dev/null || true && \
    (id -u rwddt >/dev/null 2>&1 || useradd -m -u ${NB_UID} -g ${NB_GID} -s /bin/bash rwddt)

# Set working directory
WORKDIR /home/rwddt

# Build args for reproducibility and optional notebooks
ARG DEBIAN_FRONTEND=noninteractive
ARG EUREKA_REF=2b95c5f
ARG NOTEBOOKS_REPO=https://github.com/taylorbell57/rocky-worlds-notebooks.git
ARG NOTEBOOKS_REF=717d12f
ARG INCLUDE_NOTEBOOKS=true

# Make Python stdout/stderr unbuffered for real-time logs
ENV PYTHONUNBUFFERED=1

# Use bash as default shell for consistent conda behavior
SHELL ["/bin/bash", "-c"]

# Install base tools in one layer
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential clang git curl ca-certificates libnss-wrapper htop tmux vim && \
    rm -rf /var/lib/apt/lists/*

# -------------------------------------------------------------------
# Static configuration files (tracked in repo under etc/)
# -------------------------------------------------------------------

# Global interactive shell prompt
COPY etc/profile.d/99-ps1.sh /etc/profile.d/99-ps1.sh

# Append bashrc defaults for rwddt user
COPY etc/skel/rwddt.bashrc.append /tmp/rwddt.bashrc.append
RUN cat /tmp/rwddt.bashrc.append >> /home/rwddt/.bashrc && \
    chown rwddt:rwddt /home/rwddt/.bashrc && \
    rm -f /tmp/rwddt.bashrc.append

# tmux defaults (optional but recommended)
COPY etc/tmux/tmux.conf /etc/tmux.conf

# Pre-create user dirs and make them writable for any runtime UID/GID
RUN mkdir -p /home/rwddt/.jupyter/lab/workspaces \
             /home/rwddt/.jupyter/lab/settings \
             /home/rwddt/.jupyter/labconfig \
             /home/rwddt/.local/share/jupyter \
             /home/rwddt/.config && \
    chmod -R 0777 /home/rwddt/.jupyter /home/rwddt/.local /home/rwddt/.config

# Install Python and Eureka (no pip cache stored during build).
# Clang avoids GCC 9's incomplete-type errors in NumPy limited-API builds of
# photutils, stsci.stimage, and synphot on Linux ARM64 (synphot 1.9.0 ships no
# aarch64 wheel; jwst pulls it in). It is scoped to those packages
# because clang-built OpenMP extensions that link GCC's libgomp (e.g.,
# catwoman) fail at import with undefined __kmpc_* symbols. Keep the photutils
# constraint in sync with Eureka so pip does not rebuild it with GCC below.
#
# papermill powers headless notebook execution (rwddt-headless).
# jupyter-collaboration + jupyter-server-nbmodel provide opt-in server-side
# execution (RWDDT_SERVER_EXEC=1); they are installed in the same resolve so
# pip picks versions compatible with Eureka's Jupyter pins.
RUN mamba install -y -c conda-forge python=3.13 && \
    CC=clang CXX=clang++ python -m pip install --no-cache-dir \
      "photutils<3.1" \
      stsci.stimage \
      "synphot>=1.6" && \
    python -m pip install --no-cache-dir \
      "eureka-bang[rwddt]@git+https://github.com/kevin218/Eureka.git@${EUREKA_REF}" \
      "h5py>=3.16" \
      "papermill>=2.6,<3" \
      "jupyter-collaboration>=5,<6" \
      "jupyter-server-nbmodel[lab]>=0.2.10,<0.3"

# Server-side execution is a pilot: ship it disabled at the sys-prefix level so
# the default JupyterLab behaves exactly as before. The server and frontend
# halves must be toggled together (the nbmodel frontend replaces the notebook
# cell executor and would 404 without its server extension);
# etc/jupyter/jupyter_server_config.py re-enables both when RWDDT_SERVER_EXEC=1.
RUN jupyter server extension disable --sys-prefix \
      jupyter_server_nbmodel jupyter_server_ydoc jupyter_server_fileid && \
    jupyter labextension disable --level sys_prefix \
      @datalayer/jupyter-server-nbmodel \
      @jupyter/collaboration-extension \
      @jupyter/docprovider-extension

# Jupyter config is copied after the Python install so editing it does not
# invalidate the (slow) dependency layer.
# Jupyter Server config (global)
RUN mkdir -p /etc/jupyter
COPY etc/jupyter/jupyter_server_config.py /etc/jupyter/jupyter_server_config.py

# JupyterLab defaults (system-wide)
RUN mkdir -p /opt/conda/share/jupyter/lab/settings
COPY etc/jupyter/lab/overrides.json /opt/conda/share/jupyter/lab/settings/overrides.json

# Optional example notebooks via sparse checkout
RUN if [ "${INCLUDE_NOTEBOOKS}" = "true" ]; then \
      mkdir -p /opt/default_notebooks && \
      git clone --filter=blob:none "${NOTEBOOKS_REPO}" notebooks-tmp && \
      cd notebooks-tmp && \
      git checkout "${NOTEBOOKS_REF}" && \
      git sparse-checkout init --cone && \
      git sparse-checkout set notebooks/JWST_Data_Processing && \
      mv notebooks/JWST_Data_Processing/* /opt/default_notebooks && \
      cd .. && rm -rf notebooks-tmp && \
      chmod -R go-w /opt/default_notebooks && \
      chown -R rwddt:rwddt /opt/default_notebooks; \
    else \
      mkdir -p /opt/default_notebooks && \
      chmod -R go-w /opt/default_notebooks && \
      chown -R rwddt:rwddt /opt/default_notebooks; \
    fi

# Clean caches to reduce final image size (does not remove installed packages)
RUN mamba clean -a -f -y && \
    python -m pip cache purge || true

ENV PATH="/home/rwddt/.local/bin:${PATH}"
ENV HOME=/home/rwddt
ENV SHELL=/bin/bash
ENV CONDA_ENV=base

# Make sure /home/rwddt is accessible by the external user's UID/GID
RUN chmod 1777 /home/rwddt

# Ports
EXPOSE 8888

# In-container helper commands (rwddt-status, rwddt-headless)
COPY bin/ /usr/local/bin/
RUN chmod 0755 /usr/local/bin/rwddt-*

# Copy entrypoint
COPY --chown=rwddt:rwddt entrypoint.sh /home/rwddt/entrypoint.sh
RUN chmod 0755 /home/rwddt/entrypoint.sh

ENTRYPOINT ["/home/rwddt/entrypoint.sh"]

# Image metadata
# Release builds override this from the pushed Git tag. Local builds retain an
# explicit non-release value instead of inheriting the base image's version.
ARG RWDDT_VERSION=local
LABEL org.opencontainers.image.title="RW-DDT Eureka! Container" \
      org.opencontainers.image.description="A Jupyter-based Docker environment for RW-DDT data analysis using Eureka!" \
      org.opencontainers.image.version="${RWDDT_VERSION}" \
      org.opencontainers.image.authors="Taylor James Bell <taylorbell57>" \
      org.opencontainers.image.source="https://github.com/taylorbell57/RWDDT_Eureka" \
      org.opencontainers.image.documentation="https://github.com/taylorbell57/RWDDT_Eureka/blob/main/README.md" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.licenses-url="https://github.com/taylorbell57/RWDDT_Eureka/blob/main/LICENSE" \
      io.github.taylorbell57.rwddt.eureka-ref="${EUREKA_REF}" \
      io.github.taylorbell57.rwddt.notebooks-ref="${NOTEBOOKS_REF}"
