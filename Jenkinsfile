pipeline {
    agent any
    tools {
        go 'go-1.26.11'
        nodejs 'node-24'
    }
    environment {
        GOPATH = "${WORKSPACE_TMP}/go"
        GOCACHE = "${WORKSPACE_TMP}/go-cache"
        npm_config_cache = "${WORKSPACE_TMP}/npm-cache"
        REPORT_DIR = "${WORKSPACE}/reports"
    }
    stages {
        stage('Archive Previous Reports') {
            steps {
                sh '''
                    mkdir -p "$REPORT_DIR/archive"
                    cd "$REPORT_DIR"
                    OLD_REPORTS=$(find . -maxdepth 1 -type f)
                    if [ -n "$OLD_REPORTS" ]; then
                        LAST_REPORT=$(ls -t $OLD_REPORTS | head -n 1)
                        ZIP_NAME="reports_$(date -r "$LAST_REPORT" +%Y-%m-%d_%H-%M-%S).zip"
                        python3 -m zipfile -c "archive/$ZIP_NAME" $OLD_REPORTS
                        rm -f $OLD_REPORTS
                        echo "Previous reports archived to reports/archive/$ZIP_NAME"
                    else
                        echo "No previous reports to archive"
                    fi
                '''
            }
        }
        stage('Checkout') {
            steps {
                git url: 'https://github.com/ShubhamK0816/tws-devboard.git', branch: 'main'
                script {
                    env.GIT_SHA = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    currentBuild.description = "Commit: ${env.GIT_SHA}"
                }
            }
        }
        stage('Verify Toolchain') {
            steps {
                sh 'go version'
                sh 'node -v && npm -v'
            }
        }
        stage('Lint & Static Checks') {
            steps {
                dir('frontend') {
                    sh 'npm ci'
                    sh 'npm run lint'
                }
                dir('backend') {
                    sh 'test -z "$(gofmt -l .)"'
                    sh 'go vet ./...'
                }
            }
        }
        stage('Secret Scan') {
            steps {
                sh '''
                    export PATH="$(go env GOPATH)/bin:$PATH"
                    go install github.com/zricethezav/gitleaks/v8@v8.30.1
                    gitleaks version
                    gitleaks git --redact --verbose --report-format json --report-path "$REPORT_DIR/gitleaks-report.json" .
                '''
            }
            post {
                always {
                    archiveArtifacts(
                        artifacts: 'reports/gitleaks-report.json',
                        allowEmptyArchive: true,
                        fingerprint: true
                    )
                }
            }
        }
        stage('Dependency Scan') {
            steps {
                dir('frontend') {
                    sh '''
                        npm audit --json > "$REPORT_DIR/npm_report.json" || true
                        cat "$REPORT_DIR/npm_report.json"
                    '''
                }
                dir('backend') {
                    sh '''#!/bin/bash
                        set -eo pipefail
                        go install golang.org/x/vuln/cmd/govulncheck@v1.10.0
                        $(go env GOPATH)/bin/govulncheck ./... | tee "$REPORT_DIR/govulncheck-report.txt"
                    '''
                }
            }
            post {
                always {
                    archiveArtifacts(
                        artifacts: 'reports/npm_report.json, reports/govulncheck-report.txt',
                        allowEmptyArchive: true,
                        fingerprint: true
                    )
                }
            }
        }
        stage('Build & Scan Images') {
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
                            set -eo pipefail
                            docker run --rm -i hadolint/hadolint:v2.14.0 hadolint --no-fail --no-color - < Dockerfile | tee "$REPORT_DIR/hadolint-report_frontend.txt"
                            docker build \
                                -t "${dockerHubUser}/devboard-frontend:${GIT_SHA}" \
                                -t "${dockerHubUser}/devboard-frontend:latest" \
                                .
                            sleep 10
                            trivy image --severity HIGH,CRITICAL --ignore-unfixed \
                                -f table \
                                -o "$REPORT_DIR/trivy-report_frontend.txt" \
                                "$dockerHubUser/devboard-frontend:$GIT_SHA"
                        '''
                    }
                    dir('backend') {
                        sh '''#!/bin/bash
                            set -eo pipefail
                            docker run --rm -i hadolint/hadolint:v2.14.0 hadolint --no-fail --no-color - < Dockerfile | tee "$REPORT_DIR/hadolint-report_backend.txt"
                            docker build \
                                -t "${dockerHubUser}/devboard-backend:${GIT_SHA}" \
                                -t "${dockerHubUser}/devboard-backend:latest" \
                                .
                            sleep 10
                            trivy image --severity HIGH,CRITICAL --ignore-unfixed \
                                -f table \
                                -o "$REPORT_DIR/trivy-report_backend.txt" \
                                "$dockerHubUser/devboard-backend:$GIT_SHA"
                        '''
                    }
                }
            }
            post {
                always {
                    archiveArtifacts(
                        artifacts: 'reports/hadolint-report_frontend.txt, reports/trivy-report_frontend.txt, reports/hadolint-report_backend.txt, reports/trivy-report_backend.txt',
                        allowEmptyArchive: true,
                        fingerprint: true
                    )
                }
            }
        }
        stage('SonarQube Analysis') {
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
                            echo 'SonarQube scan or Quality Gate failed.'
                        }
                    }
                }
            }
        }
        stage('SonarQube Report') {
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
        stage('Unit Tests') {
            steps {
                dir('frontend') {
                    sh 'npm run test'
                }
                dir('backend') {
                    sh 'go test ./...'
                }
            }
        }
        stage('Push to Docker Hub') {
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
                        docker push "${dockerHubUser}/devboard-frontend:${GIT_SHA}"
                        docker push "${dockerHubUser}/devboard-frontend:latest"
                        docker push "${dockerHubUser}/devboard-backend:${GIT_SHA}"
                        docker push "${dockerHubUser}/devboard-backend:latest"
                    '''
                }
            }
        }
    }
    post {
        always {
            sh '''
                docker logout || true
                docker logout dhi.io || true
            '''
        }
    }
}