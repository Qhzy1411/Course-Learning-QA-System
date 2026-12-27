FROM python:3.12-slim AS llama-build
RUN apt-get update && apt-get install -y --no-install-recommends cmake g++ make ca-certificates
ADD --checksum=sha256:2d3a11b872437100111b2fbd6c7e95aa121bd903a0a91c85dd62c7b2dd62051d https://github.com/ggml-org/llama.cpp/archive/refs/tags/b13729.tar.gz /tmp/llama.tar.gz
RUN mkdir /src && tar -xzf /tmp/llama.tar.gz --strip-components=1 -C /src && \
    cmake -S /src -B /src/build -DCMAKE_BUILD_TYPE=Release \
      -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON \
      -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON \
      -DLLAMA_OPENSSL=OFF && \
    cmake --build /src/build --config Release --target llama-server -j 2

FROM python:3.12-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ATLAS_DATA=/var/lib/atlas
WORKDIR /srv/atlas
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -r -m atlas && mkdir -p /var/lib/atlas /srv/atlas/local && chown atlas /var/lib/atlas /srv/atlas/local
COPY services ./services
COPY tools/seed.py tools/materials.py ./tools/
COPY web ./web
USER atlas

FROM runtime AS inference
USER root
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1
COPY --from=llama-build /src/build/bin/ /opt/llama/
ENV ATLAS_LLAMA_SERVER=/opt/llama/llama-server LD_LIBRARY_PATH=/opt/llama
USER atlas
CMD ["python","-m","services.model"]
