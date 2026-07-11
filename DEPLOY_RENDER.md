# Deploy to Render - Free Hosting Guide

This guide will walk you through deploying your Duplicate Image Finder to Render's free tier.

## Prerequisites

1. A GitHub account
2. Your code pushed to a GitHub repository
3. A Render account (sign up at https://render.com)

## Step 1: Prepare Your Repository

Make sure your repository has these files:
- `app.py` (main application)
- `requirements.txt` (Python dependencies)
- `Procfile` (process declaration)
- `templates/` folder with HTML files
- `.gitignore` (to exclude unnecessary files)

## Step 2: Sign Up for Render

1. Go to https://render.com
2. Click "Get Started" or "Sign Up"
3. Sign up with your GitHub account (easiest option)
4. Authorize Render to access your repositories

## Step 3: Create a New Web Service

1. Click the "New +" button in the Render dashboard
2. Select "Web Service"
3. Connect your GitHub repository
4. Select the repository containing your Duplicate Image Finder

## Step 4: Configure Your Service

Fill in the following settings:

**Name**: `duplicate-image-finder` (or any name you prefer)

**Environment**: `Python 3`

**Build Command**: 
```bash
pip install -r requirements.txt
```

**Start Command**:
```bash
gunicorn app:app
```

**Plan**: Select "Free" (this gives you 512 MB RAM, 0.1 CPU, and 100 GB bandwidth)

## Step 5: Set Environment Variables (Optional)

Click on "Environment" tab and add these if needed:

- `PYTHON_VERSION`: `3.9.0`
- `FLASK_ENV`: `production`

## Step 6: Deploy

1. Click "Create Web Service"
2. Render will automatically:
   - Clone your repository
   - Install dependencies
   - Build your application
   - Deploy it

This process takes about 2-3 minutes for the first deployment.

## Step 7: Access Your Application

Once deployed, Render will provide you with a URL like:
```
https://duplicate-image-finder.onrender.com
```

Your app will be live and accessible worldwide!

## Important Notes

### Free Tier Limitations
- **Sleep Mode**: Apps on the free tier sleep after 15 minutes of inactivity
- **Wake Up Time**: First request after sleep takes ~30 seconds to wake up
- **Monthly Hours**: 750 hours/month (enough for 24/7 operation)
- **Bandwidth**: 100 GB/month

### Persistent Storage
Render's free tier has **ephemeral storage**, meaning:
- Uploaded images are deleted when the app restarts
- For persistent storage, upgrade to the paid tier ($7/month)

### File Uploads Warning
Since the free tier has ephemeral storage:
- Uploaded images will be lost on restart
- Difference/heatmap visualizations will be regenerated on each request
- This is fine for demo purposes

## Step 8: Custom Domain (Optional)

To use a custom domain:
1. Go to your service settings
2. Click "Custom Domains"
3. Add your domain (e.g., `yourdomain.com`)
4. Update your DNS settings as instructed by Render

## Troubleshooting

### Issue: "Module not found" errors
**Solution**: Make sure all dependencies are in `requirements.txt`

### Issue: OpenCV import errors
**Solution**: Add `opencv-python-headless==4.7.0.72` to requirements.txt (already included)

### Issue: NumPy compatibility errors
**Solution**: Pin numpy version in requirements.txt:
```
numpy==1.26.4
```

### Issue: App crashes on startup
**Solution**: Check the logs in Render dashboard for error messages

## Alternative: Deploy with render.yaml

Create a `render.yaml` file in your repository root:

```yaml
services:
  - type: web
    name: duplicate-image-finder
    env: python
    buildCommand: pip install -r requirements.txt
    startCommand: gunicorn app:app
    plan: free
    envVars:
      - key: PYTHON_VERSION
        value: 3.9.0
      - key: FLASK_ENV
        value: production
```

Then deploy using Render's Blueprint feature.

## Monitoring

Render provides:
- Real-time logs
- Performance metrics
- Uptime monitoring
- Automatic HTTPS

Access these from your Render dashboard.

## Updating Your App

Every time you push to GitHub:
1. Render automatically detects the change
2. Rebuilds and redeploys your app
3. No manual intervention needed

## Cost

**Free Tier**: $0/month
- 512 MB RAM
- 0.1 CPU
- 100 GB bandwidth
- 750 hours/month
- Sleep after 15 min inactivity

**Paid Tier**: $7/month (if you need more)
- 512 MB RAM
- 0.5 CPU
- No sleep mode
- Persistent storage

## Support

- Render Docs: https://render.com/docs
- Render Community: https://community.render.com

---

Your Duplicate Image Finder will be live at: `https://your-app-name.onrender.com`