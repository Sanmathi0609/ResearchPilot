🔬 ResearchPilot – AI-Powered Autonomous Research Assistant

ResearchPilot is an AI-powered research assistant designed to automate the process of discovering, validating, analysing and summarising academic research papers.

Instead of manually searching through multiple research papers, ResearchPilot helps users explore a research topic through an automated workflow that combines research retrieval, AI-powered analysis, validation and execution monitoring.

🎯 Project Objective

The objective of ResearchPilot is to simplify academic research by building an autonomous AI agent capable of carrying out a research task from an initial user request to a structured research report.

✨ Key Features

- Automated Research Discovery: Retrieves relevant academic research papers based on user-provided topics.
- Paper Validation: Validates retrieved research data and filters duplicate entries.
- AI-Powered Analysis: Uses Google's Gemini API to analyse research papers.
- Research Summarisation: Generates structured summaries, comparisons, research gaps and conclusions.
- Execution Monitoring: Tracks workflow stages and records execution logs.
- Error Handling: Implements retry mechanisms with exponential backoff for handling temporary failures.
- Safety Mechanisms: Includes input validation and safeguards for handling untrusted research content.

⚙️ System Architecture

ResearchPilot follows a modular architecture with separate components responsible for different stages of the research workflow.

Workflow

1. User Input: The user provides a research topic.
2. Research Finder: Searches for relevant academic papers.
3. Data Validation: Validates paper information and removes duplicates.
4. Research Analyst: Processes the retrieved papers using the Gemini API.
5. AI Analysis: Generates summaries, comparisons, research gaps and conclusions.
6. Report Generation: Organises the analysis into a structured research output.
7. Execution Monitoring: Records workflow progress, errors and execution traces.

🛠️ Technology Stack

Category| Technologies
Programming Language| Python
AI Model Integration| Google Gemini API
Research Retrieval| arXiv API, Crossref API
User Interface| Streamlit
Data Processing| Python
Data Storage| JSON / SQLite
Testing| Pytest
Development Environment| Visual Studio Code
Version Control| Git & GitHub

📁 Project Structure

ResearchPilot/
│
├── controller/
│   ├── __init__.py
│   ├── agent_controller.py
│   ├── execution_log.py
│   ├── interfaces.py
│   ├── models.py
│   ├── retry.py
│   └── safety.py
│
├── tests/
│   ├── __init__.py
│   ├── fakes.py
│   ├── test_adapters.py
│   ├── test_agent.py
│   ├── test_analyst.py
│   ├── test_controller.py
│   ├── test_retry.py
│   ├── test_safety.py
│   └── test_stage1.py
│
├── adapters.py
├── agent.py
├── app.py
├── main.py
├── research_analyst.py
├── research_finder.py
├── storage.py
├── requirements.txt
├── .gitignore
└── README.md

🚀 Installation and Setup

1. Clone the Repository

git clone YOUR_GITHUB_REPOSITORY_URL

2. Navigate to the Project Directory

cd ResearchPilot

3. Install Dependencies

python -m pip install -r requirements.txt

4. Configure Environment Variables

Create a ".env" file in the project root directory.

Add your Gemini API key:

GEMINI_API_KEY=your_api_key_here

Keep your API key private. Never upload your ".env" file to GitHub.

5. Run the Application

For the command-line application:

python main.py

For the Streamlit interface, if configured:

python -m streamlit run app.py

🧪 Testing

ResearchPilot includes automated tests for its core components.

Run the test suite using:

python -m pytest -q

Current test result: 49 test cases passed.

🔐 Safety and Reliability

ResearchPilot incorporates several mechanisms to improve reliability:

- Input validation before executing research tasks.
- Validation of retrieved research paper data.
- Handling of untrusted content from external research sources.
- Controlled retry attempts for temporary failures.
- Execution logging and error tracking.
- API key management through environment variables.

🌍 Potential Applications

- Academic literature reviews.
- Research topic exploration.
- Identification of research gaps.
- Comparison of existing research approaches.
- Early-stage technical research and investigation.

🔮 Future Enhancements

- Integration with additional academic research databases.
- Improved citation and reference verification.
- Advanced research comparison and evaluation.
- Exportable PDF research reports.
- Enhanced autonomous planning and tool execution.
- Improved research visualization and interactive dashboards.

👥 Team

Project: ResearchPilot
Category: Autonomous AI Agent / AI for Research
Development: Collaborative Team Project

📄 License

Add the project's selected open-source license here. For example, an MIT License requires an accompanying "LICENSE" file.

---

ResearchPilot – Turning research questions into structured insights through autonomous AI.
