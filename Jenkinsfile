pipeline{
    agent any
    tools {
        go 'go-1.26'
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
                        sh 'go fmt'
                        sh 'go vet'
                    }
            }
        }
        stage('CI-Secret-Scan') {
            steps {
                sh '''
                # Add Go's bin directory to PATH
                export PATH=$PATH:$(go env GOPATH)/bin
                
                # Installs only if gitleaks is not already cached on the node
                command -v gitleaks >/dev/null 2>&1 || go install ://github.com
                
                # Scan the repository and git history
                gitleaks detect --source . --verbose
                '''
            }
        }
    }
}