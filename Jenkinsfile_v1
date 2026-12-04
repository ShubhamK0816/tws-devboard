pipeline{
    agent any
    tools {
        go 'go-1.26.11'
        nodejs 'node-24'
    }
    environment {
        GOPATH = "${WORKSPACE_TMP}/go"
        GOCACHE = "${WORKSPACE_TMP}/go-cache"
        npm_config_cache = "${WORKSPACE_TMP}/npm-cache"
    }
    stages{
        stage ("Checkout Code from git"){
            steps{
                git url: "https://github.com/ShubhamK0816/tws-devboard.git", branch: "main"
            }
        }
        stage ("Verify go and node versions"){
            steps{
                sh "go version"
                sh 'node -v && npm -v'
            }
        }
        stage ("CI Code Quality Check"){
            steps{
                dir('frontend'){
                    sh 'npm ci'
                    sh 'npm run lint'
                    }
                    dir('backend'){
                        sh 'go fmt ./...'
                        sh 'go vet ./...'
                    }
            }
        }
        stage('CI-Secret-Scan'){
            steps{
                sh '''
                export PATH="$(go env GOPATH)/bin:$PATH"
                command -v gitleaks || go install github.com/zricethezav/gitleaks/v8@v8.30.1
                gitleaks version
                gitleaks git --redact --verbose .
                '''
            }
        }
        stage('Dependency-Scan'){
            steps{
                dir('frontend'){
                    sh '''
                    npm audit --json > npm_report.json || true
                    cat npm_report.json
                    '''
                }
                dir('backend'){
                    sh '''
                        go install golang.org/x/vuln/cmd/govulncheck@latest
                        $(go env GOPATH)/bin/govulncheck ./...\
                        '''
                }
            }
        }
        stage('DockerFile-ImageScan'){
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'dockerHubCreds',
                    passwordVariable: 'dockerHubPass',
                    usernameVariable: 'dockerHubUser'
                )]) {
                    sh '''
                    echo "$dockerHubPass" | docker login -u "$dockerHubUser" --password-stdin
                    echo "$dockerHubPass" | docker login dhi.io -u "$dockerHubUser" --password-stdin
                  '''
                    dir('frontend') {
                        sh '''#!/bin/bash
                            set -o pipefail
                            docker run --rm -i hadolint/hadolint:v2.14.0 hadolint --no-fail --no-color - < Dockerfile | tee hadolint-report_frontend.txt
                            docker build -t "${dockerHubUser}/devboard-frontend:latest" .
                            sleep 10
                            trivy image --severity HIGH,CRITICAL --ignore-unfixed \
                            -f table \
                            -o trivy-report_backend.txt \
                            "$dockerHubUser/devboard-backend:latest"
                        '''
                    }
                    dir('backend') {
                        sh '''#!/bin/bash
                            set -o pipefail
                            docker run --rm -i hadolint/hadolint:v2.14.0 hadolint --no-fail --no-color - < Dockerfile | tee hadolint-report_backend.txt
                            docker build -t "${dockerHubUser}/devboard-backend:latest" .
                            sleep 10
                            trivy image --severity HIGH,CRITICAL --ignore-unfixed -f table -o trivy-report_frontend.txt "$dockerHubUser/devboard-frontend:latest"
                        '''
                    }
                }
            }
        }
        stage('SonarQube Scan') {
            steps {
                withCredentials([string(
                credentialsId: 'sonar-token',
                variable: 'SONAR_TOKEN'
                )]) {
                    script {
                        def scanStatus = sh(
                            returnStatus: true,
                            script: '''
                            docker run --rm \
                            -e SONAR_HOST_URL="http://13.204.50.141:9000" \
                            -e SONAR_TOKEN="$SONAR_TOKEN" \
                            -v "$WORKSPACE:/usr/src" \
                            -w /usr/src \
                            sonarsource/sonar-scanner-cli \
                            -Dsonar.qualitygate.wait=true
                            '''
                            )
                            echo "SonarQube scanner exit code: ${scanStatus}"
                            if (scanStatus != 0) {
                                currentBuild.result = 'UNSTABLE'
                                echo "SonarQube scan or Quality Gate failed."
                                }
                                }
                    }
                }
            }
            stage('Generate SonarQube HTML Report') {
                steps {
                    withCredentials([string(
                        credentialsId: 'sonar-token',
                        variable: 'SONAR_TOKEN'
                        )]) {
                            sh '''
                            export SONAR_HOST_URL="http://13.204.50.141:9000"
                            export SONAR_PROJECT_KEY="tws-devboard"
                            mkdir -p reports
                            python3 scripts/generate_sonar_report.py
                            '''
                            }
                        }
                        post {
                            always {
                                archiveArtifacts(
                                    artifacts: 'reports/sonarqube-report.html',
                                    allowEmptyArchive: true,
                                    fingerprint: true
                                    )
                                    }
                                }
                            }
                            stage('Code-Tests'){
                                steps{
                                    dir('frontend'){
                                        sh "npm run test"
                                    }
                                    dir('backend'){
                                        sh "go test"
                                    }
                                }
                            }
                            stage('Docker-Push') {
                                when {
                                    expression {
                                        return currentBuild.currentResult == 'SUCCESS'
                                        }
                                        }
                                        steps {
                                            withCredentials([usernamePassword(
                                                credentialsId: 'dockerHubCreds',
                                                passwordVariable: 'dockerHubPass',
                                                usernameVariable: 'dockerHubUser'
                                                )]) {
                                                    sh '''
                                                    echo "$dockerHubPass" | docker login -u "$dockerHubUser" --password-stdin
                                                    docker push "${dockerHubUser}/devboard-frontend:latest"
                                                    docker push "${dockerHubUser}/devboard-backend:latest"
                                                    docker logout
                                                    '''
                                                    }
                                                    }
                                                    }
                            }
                    }