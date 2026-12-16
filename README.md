## RAG Chatbot

This is a [RAG (Retrieval-Augmented Generation)](./docs/images/sequential_flow.png) model implemented to be integrated as a legal chatbot assistant service in a Lawyer Booking system.


## Requirements

- Python 3.11 or later

#### Install Python using MiniConda

1) Download and install MiniConda from [here](https://docs.anaconda.com/free/miniconda/#quick-command-line-install)
2) Create a new environment using the following command:
```bash
conda create -n rag python=3.11
```
3) Activate the environment:
```bash
conda activate rag
```

### (Optional) Setup you command line interface for better readability

```bash
PS1="\[\033[01;32m\]\u@\h:\w\n\[\033[00m\]\$"
```


## Installation

### Install the required packages

```bash
pip install -r requirements.txt
```

### Setup the environment variables

```bash
cp .env.example .env
```

Set your environment variables in the `.env` file. Like `OPENAI_API_KEY` value.

## Run Docker Compose Services


```bash
cd docker
sudo docker compose up  -f <file_name> -d
```


## Run the FastAPI server

**run it inside the src dir.**
```bash
uvicorn main:app --reload --host 127.0.0.1 --port 5000
```

The API is configured for local use. Put authentication and project-level authorization in place before exposing it to other users. A fresh checkout starts with an empty vector store. Use the bundled legal sources to build a local index or follow the [benchmark setup](eval/README.md).
## API Documentation

### API Endpoints Overview

The system provides a comprehensive set of RESTful endpoints for data management, processing, and NLP operations:

![API Endpoints Summary](./docs/images/API_Endpoints_Summary.png)

### Interactive API Documentation (Postman collection & Swagger UI)

Once the server is running, access the interactive API documentation at:
```
http://localhost:5000/docs
```
**You can** test the endpoints **directly from the Swagger UI**.

**you can** also **import** the provided **Postman collection** located at [HERE](./docs/postman/rag-chatbot.postman_collection.json) **into your Postman application**:
### Comprehensive API Documentation

For detailed documentation, see the **[API Documentation folder](./docs/api_docs/)** 

For detailed workflow diagrams, see that **[image](./docs/images/MongoDB_Qdrant.png)** as well


## References and Official Documentation  
for the **embedding**, **chat generation** and **others**, refer to the following:
- [OpenAI Documentation](https://platform.openai.com/docs/)
- [Cohere Documentation](https://docs.cohere.com/docs)
- [Cohere Models Documentation](https://docs.cohere.com/docs/models)
- [LangChain Documentation](https://python.langchain.com/docs/)
  
- [ollama Documentation](https://docs.ollama.com/)
- [ollama openAI compatibility Documentation](https://docs.ollama.com/api/openai-compatibility)
- [ngrok Documentation](https://ngrok.com/docs)
- [pyngrok Documentation](https://pyngrok.readthedocs.io/en/latest/)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [uvicorn Documentation](https://www.uvicorn.org/)
- [gunicorn Documentation](https://gunicorn.org/)

- [Docker Documentation](https://docs.docker.com/)
- [Docker Compose Documentation](https://docs.docker.com/compose/)

- [mongodb Documentation](https://www.mongodb.com/docs/)
- [qdrant Documentation](https://qdrant.tech/documentation/)

- [mini-rag course, by: Abu Bakr Soliman](https://youtube.com/playlist?list=PLvLvlVqNQGHCUR2p0b8a0QpVjDUg50wQj&si=wkmo-cod8i70qj2w)
  
- [What is RAG (Retrieval-Augmented Generation) Guide by Confluent](https://www.confluent.io/learn/retrieval-augmented-generation-rag/)

<!-- - [jinja Documentation](https://jinja.palletsprojects.com/en/3.1.x/) -->
<!-- 
- [python-dotenv Documentation](https://saurabh-kumar.com/python-dotenv/)
- [pydantic Documentation](https://docs.pydantic.dev/latest/) -->
  
- [prometheus Documentation](https://prometheus.io/docs/introduction/overview/)
- [nginx Documentation](https://nginx.org/en/docs/)
- [uv package manager github](https://github.com/astral-sh/uv)
- [grafana Documentation](https://grafana.com/docs/grafana/latest/)

